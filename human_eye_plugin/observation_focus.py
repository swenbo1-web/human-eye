"""Observe a current source triangle or task region with at most one corrective view."""
from __future__ import annotations

from bisect import bisect_right
from dataclasses import dataclass, field
from fractions import Fraction
import hashlib
from heapq import heappop, heappush
from io import BytesIO
import json
import math
from pathlib import Path
import time

import numpy as np
from PIL import Image

from .active_observation import (
    canonical_triangle, clip_convex, clip_halfspace, cross, dot, fingerprint, signed_area, subtract, vector,
)
from .active_observation_host import CAMERA_DIRECTIONS
from .active_observation_images import _meshes_from_objects
from .attention_raster import _SPARSE_GRID_SIZE, sample_attention_pixels, select_sparse_attention_view
from .attention_rendering import _contrasting_boundaries
from .blender_host import BlenderHostError, _observation_target_cameras
from .query_policy import MAX_SOURCE_REGION_TRIANGLES, validate_source_region_query
from .source_region import (
    SOURCE_INDEX_DOMAIN, _MIN_BOUNDARY_PIXELS, _MIN_RGB_CONTRAST, _MIN_SURFACE_PIXELS,
    _capture_region_frame, _generation, _interval, _object_index,
    _region_image_store, _source_ref, _world_box_source_indices, prepare_region,
)
from .task_query import _surface_pair_measurement


# Limit the additive component value in both full and brief MCP responses.
_FOCUS_COMPONENT_VALUE_BYTES_LIMIT = 1024
_FOCUS_COMPONENT_SCOPE = 'one_target_vertex_connected_component_to_reference_whole_object'
_FOCUS_PROBE_FACE_LIMIT = 16_384
_FOCUS_PROBE_VERTEX_LIMIT = 65_536
_FOCUS_TILT_LAYERS = ((22.5, "TILT_SHALLOW"), (67.5, "TILT_STEEP"))
_FOCUS_APERTURE_FACE_LIMIT = 4096
_FOCUS_PROPOSAL_SCOPE_GUARD_BITS = 40
_FOCUS_APERTURE_EDGE_LIMIT = 512
_FOCUS_APERTURE_LOOP_LIMIT = 32
_FOCUS_APERTURE_VIEW_LIMIT = 16
_FOCUS_THICK_CREASE_LIMIT = 1024
_FOCUS_THICK_RIM_LIMIT = 16
_FOCUS_CHANNEL_SECTION_LIMIT = 12
_FOCUS_CHANNEL_FACE_VISIT_LIMIT = 32_768
_FOCUS_CHANNEL_REFINEMENT_FACE_LIMIT = 4096
_FOCUS_CHANNEL_REFINEMENT_VERTEX_LIMIT = 256
_FOCUS_CHANNEL_REFINEMENT_COORDINATE_BITS = 1024
_FOCUS_CHANNEL_REFINEMENT_FAN_LIMIT = 16
_FOCUS_CHANNEL_REFINEMENT_FAN_SPOKE_LIMIT = 2048
_FOCUS_CHANNEL_REFINEMENT_CREASE_CHECK_LIMIT = 1024
_FOCUS_CHANNEL_PLANAR_FAN_METERS = (
    'candidate_fans', 'certified_fans', 'spokes_checked', 'valence_limit_rejections', 'spoke_limit_rejections',
)
_FOCUS_CHANNEL_STRAIGHT_CREASE_METERS = (
    'candidate_fans', 'certified_fans', 'spokes_checked', 'half_plane_checks', 'work_limit_rejections',
)
_FOCUS_RECTANGULAR_CHANNEL_LAYER_LIMIT = 24
_FOCUS_RECTANGULAR_CHANNEL_FACE_LIMIT = 512
_FOCUS_RECTANGULAR_PARTIAL_CONSTRAINT_LIMIT = 2048
_FOCUS_RECTANGULAR_PARTIAL_VERTEX_LIMIT = 64
_FOCUS_RECTANGULAR_PARTIAL_VERTEX_VISIT_LIMIT = 8192
_FOCUS_LOCALIZED_SAMPLE_LIMIT = 64
_FOCUS_LOCALIZED_VIEW_LIMIT = 4
_FOCUS_LOCALIZED_SCANLINE_LIMIT = 2048
_FOCUS_ITERATIVE_BATCH_SIZE = 8
_FOCUS_FOREGROUND_OWNER_LIMIT = 4
_FOCUS_FOREGROUND_FACE_LIMIT = 128
_FOCUS_FOREGROUND_SCANLINE_LIMIT = 8192
_FOCUS_FOREGROUND_SPAN_CHECK_LIMIT = 8192
_FOCUS_FOREGROUND_PROOF_LIMIT = 192
_FOCUS_FOREGROUND_CLIP_GUARD = Fraction(1, 1 << 32)
_FOCUS_OCCLUDER_FRAME_POINTS = 16
_FOCUS_OCCLUDER_MESH_FACE_LIMIT = 4096
_FOCUS_OCCLUDER_COMPONENT_FACE_LIMIT = 256
_FOCUS_OCCLUDER_SUPPORT_LIMIT = 24_576
_FOCUS_OCCLUDER_VIEW_LIMIT = 4
_FOCUS_OCCLUDER_PATCH_ROW_LIMIT = 1024
_FOCUS_CROSS_PLANE_FACE_LIMIT = 512
_FOCUS_CROSS_PLANE_CELL_CHECK_LIMIT = 4096
_FOCUS_CROSS_PLANE_CELL_LIMIT = 64
_FOCUS_CROSS_PLANE_VIEW_LIMIT = 3
_FOCUS_CROSS_PLANE_SLOPE_LIMIT = 16
_FOCUS_TESSELLATION_FACE_LIMIT = 2048
_FOCUS_TESSELLATION_INDEX_FACE_LIMIT = 8192
_FOCUS_TESSELLATION_MIN_FACES = 128
_FOCUS_TESSELLATION_LOOP_LIMIT = 4
_FOCUS_TESSELLATION_CORNER_LIMIT = 24
_FOCUS_TESSELLATION_PIECE_LIMIT = 32
_FOCUS_TESSELLATION_COMPONENT_LIMIT = 16
_FOCUS_SIDE_CHANNEL_WALL_LIMIT = 128
_FOCUS_SIDE_CHANNEL_CELL_CHECK_LIMIT = 512
_FOCUS_SIDE_CHANNEL_BOX_CHECK_LIMIT = 4096
_FOCUS_SIDE_CHANNEL_BOX_VERTEX_LIMIT = 32_768
_FOCUS_SIDE_CHANNEL_FRAGMENT_LIMIT = 64
_FOCUS_SIDE_CHANNEL_VERTEX_LIMIT = 64
_FOCUS_SIDE_CHANNEL_COORDINATE_BITS = 1024
_FOCUS_SIDE_CHANNEL_RAY_LIMIT = 4
_FOCUS_SIDE_CHANNEL_CLEARANCE = Fraction(1, 1 << 30)


def _scaled_cross(points):
    # Independent powers of two preserve direction and keep the area tie-break
    # comparable across very small and very large evaluated world coordinates.
    with np.errstate(over='ignore'):
        edges = points[:, 1:] - points[:, :1]
    overflow = ~np.isfinite(edges).all(axis=(1, 2))
    if overflow.any():
        half = points[overflow] * .5
        edges[overflow] = half[:, 1:] - half[:, :1]
    exponents = np.frexp(np.max(np.abs(edges), axis=2))[1]
    edges = np.ldexp(edges, -exponents[:, :, None])
    return np.cross(edges[:, 0], edges[:, 1]), exponents.sum(axis=1) + 2 * overflow


def select_triangle(mesh, focus, check_budget):
    """Rank oriented world faces. Angles only propose a focus; pixels decide success."""
    faces = mesh['faces']
    explicit = isinstance(focus, dict) and 'source_triangle_index' in focus
    start, end = (focus['source_triangle_index'], focus['source_triangle_index'] + 1) if explicit else (0, len(faces))
    if end > len(faces):
        raise ValueError('focus_source_triangle_out_of_range')
    vertices = None if explicit else np.asarray(mesh['vertices'], dtype=np.float64)
    preferred = None
    if isinstance(focus, dict) and 'normal_world' in focus:
        preferred = np.asarray(focus['normal_world'], dtype=np.float64)
        preferred /= np.linalg.norm(preferred)
    registered = np.array(list(CAMERA_DIRECTIONS.values()), dtype=np.float64)
    registered /= np.linalg.norm(registered, axis=1)[:, None]
    best_key, best = None, None
    # Bound temporary buffers and provide a cancellation point even on dense targets.
    for offset in range(start, end, 1024):
        check_budget('focus_select_faces')
        if explicit:
            points = np.array([[mesh['vertices'][v] for v in faces[offset]]], dtype=np.float64)
        else:
            points = vertices[np.asarray(faces[offset:min(offset + 1024, end)], dtype=np.intp)]
        with np.errstate(over='raise', invalid='raise', divide='raise'):
            normals, exponents = _scaled_cross(points)
            scales = np.max(np.abs(normals), axis=1)
            rows = np.flatnonzero(scales > 0)
            if not rows.size:
                continue
            normals = normals[rows] / scales[rows, None]
            lengths = np.linalg.norm(normals, axis=1)
            normals /= lengths[:, None]
            # A new world direction outranks area. Source order breaks exact ties.
            if preferred is not None:
                score = normals @ preferred
                if score.max() <= 0:
                    continue
            else:
                score = -np.max(normals @ registered.T, axis=1)
            tied = np.flatnonzero(score == score.max())
            # Compare double areas without multiplying a large scale by its length.
            areas = exponents[rows[tied]] + np.log2(scales[rows[tied]]) + np.log2(lengths[tied])
            local = int(np.argmax(areas))
            winner = tied[local]
            source_index = offset + int(rows[winner])
            rank = (float(score[winner]), float(areas[local]), -source_index)
            if best_key is None or rank > best_key:
                best_key, best = rank, (source_index, normals[winner].tolist())
    return best


def _unit_exact_normal(direction):
    scale = max(map(abs, direction))
    if not scale:
        return None
    values = np.asarray([float(x / scale) for x in direction], dtype=np.float64)
    return (values / np.linalg.norm(values)).tolist()


def select_task_region(captured, binding, object_index, task_region, check_budget):
    """Select source rows from the exact closed box or a centroid-to-reference-box tie.

    The reference's complete current evaluated mesh supplies a world AABB.
    Its exact squared distance to each target triangle's centroid sets priority;
    equal distances use source order. An explicit task box fixes membership.
    """
    check_budget('before_task_region_selection')
    reference_index = _object_index(binding, task_region['reference'])
    if object_index == reference_index:
        raise ValueError('focus_task_region_distinct_reference_required')
    mesh = captured['meshes'][object_index]
    ref_mesh = captured['meshes'][reference_index]
    ref_xyz = np.asarray(ref_mesh['vertices'], dtype=np.float64)
    lo, hi = vector(ref_xyz.min(axis=0).tolist()), vector(ref_xyz.max(axis=0).tolist())
    box = task_region.get('world_box_m')
    candidates = range(len(mesh['faces']))
    if box is not None:
        points = np.asarray(mesh['vertices'], dtype=np.float64)
        faces = np.asarray(mesh['faces'], dtype=np.intp)
        candidates = _world_box_source_indices(points, faces, box).tolist()
        if len(candidates) > MAX_SOURCE_REGION_TRIANGLES:
            raise ValueError('focus_task_region_triangle_limit')
    check_budget('after_task_region_candidates')

    minimum = primary = direction = None
    nearest = []
    nearest_count = 0
    for ordinal, index in enumerate(candidates):
        if ordinal % 64 == 0:
            check_budget('focus_task_region_reference_ranking')
        a, b, c = (vector(mesh['vertices'][i]) for i in mesh['faces'][index])
        face_normal = cross(subtract(b, a), subtract(c, a))
        scale = max(map(abs, face_normal))
        if not scale:
            continue
        centroid = ((x + y + z) / 3 for x, y, z in zip(a, b, c))
        distance = sum(max(l - x, x - h, 0) ** 2 for x, l, h in zip(centroid, lo, hi))
        if minimum is None or distance < minimum:
            minimum = distance
            primary = index
            direction = face_normal
            nearest = []
            nearest_count = 0
        if box is None and distance == minimum:
            nearest_count += 1
            if nearest_count <= MAX_SOURCE_REGION_TRIANGLES:
                nearest.append(index)
    if nearest_count > MAX_SOURCE_REGION_TRIANGLES:
        raise ValueError('focus_task_region_triangle_limit')
    check_budget('after_task_region_selection')

    normal = None if direction is None else _unit_exact_normal(direction)
    group = nearest if box is None else candidates
    return {
        'source_triangle_indices': group, 'primary_source_triangle_index': primary,
        'front_normal_world': normal, 'reference': binding['objects'][reference_index],
        'selection_policy': {
            'group': 'minimum_centroid_distance_to_reference_world_aabb' if box is None
                     else 'all_three_vertices_in_world_closed_box',
            'primary': 'minimum_centroid_distance_to_reference_world_aabb_then_source_order',
            'reference_effect': 'group_and_primary' if box is None else 'primary_only',
        },
        'empty_reason': ('no_source_triangles_in_task_world_box' if box is not None and not group
                         else 'no_matching_nondegenerate_source_triangle'),
    }


def _vertex_connected_triangle_rows(faces, seed, check_budget):
    """Walk source vertex indices, with no edge-sharing or coordinate welding requirement."""
    incident = {}
    for index, face in enumerate(faces):
        if index % 128 == 0:
            check_budget('focus_component_adjacency')
        for vertex in face:
            incident.setdefault(vertex, []).append(index)

    visited, pending = {seed}, [seed]
    scanned = 0
    while pending:
        if scanned % 128 == 0:
            check_budget('focus_component_walk')
        row = pending.pop()
        scanned += 1
        for vertex in faces[row]:
            # All source faces incident to this vertex are now reachable.
            for other in incident.pop(vertex, ()):
                if other not in visited:
                    visited.add(other)
                    pending.append(other)
    return sorted(visited)


def _focus_component_value_bytes(value):
    return len(json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(',', ':')).encode('utf-8'))


def _nearest_surface_component(captured, binding, object_index, reference, ordered_sha, primary, distance,
                               work, stages, check_budget):
    started = time.perf_counter_ns()
    check_budget('before_focus_component')
    faces = captured['meshes'][object_index]['faces']
    if len(faces) > MAX_SOURCE_REGION_TRIANGLES:
        reason = 'focus_component_triangle_limit'
    else:
        rows = _vertex_connected_triangle_rows(faces, primary, check_budget)
        work.update(focus_component_face_scans=len(faces), focus_component_rows=len(rows))
        component_reference = _source_ref(captured, binding, object_index, rows, ordered_sha)
        # The component contains a witness for the whole target's minimum.
        # Restricting to it keeps that distance with no additional solve.
        component = {'status': 'measured', 'scope': _FOCUS_COMPONENT_SCOPE,
                     'region_ref': component_reference, 'distance_m': distance}
        if _focus_component_value_bytes(component) > _FOCUS_COMPONENT_VALUE_BYTES_LIMIT:
            reason = 'focus_component_text_budget'
        else:
            # An observation may be valid even if its identifiers cannot be used
            # by source_region. Publish only a ref the existing query admits.
            try:
                validate_source_region_query({
                    'mode': 'source_region', 'region_ref': component_reference,
                    'reference': {'id': reference['host_id']}, 'requested_facts': ['surface_proximity'],
                })
            except ValueError:
                reason = 'focus_component_reference_unavailable'
            else:
                reason = None
    if reason is not None:
        component = {'status': 'unknown', 'scope': _FOCUS_COMPONENT_SCOPE, 'reason': reason}
    check_budget('after_focus_component')
    work['focus_component_value_bytes'] = _focus_component_value_bytes(component)
    stages['focus_component_preparation'] = _interval(started)
    return component


def _select_nearest_surface(captured, binding, object_index, task_region, ordered_sha,
                            cache, work, stages, check_budget, nearest_measurement=None):
    reference_index = _object_index(binding, task_region['reference'])
    if object_index == reference_index:
        raise ValueError('focus_task_region_distinct_reference_required')
    objects = [binding['objects'][i] for i in (object_index, reference_index)]
    rows = [captured['meshes'][i] for i in (object_index, reference_index)]
    task = {
        'source_triangle_indices': [], 'primary_source_triangle_index': None,
        'front_normal_world': None, 'reference': objects[1],
        'selection_policy': {
            'group': 'one_nearest_surface_witness_target_triangle',
            'primary': 'exact_surface_proximity_winning_triangle',
            'reference_effect': 'group_and_primary',
        },
    }

    def unknown(reason):
        task.update(empty_reason=reason, nearest_surface={'status': 'unknown', 'reason': reason})
        return task

    if binding['capture_state'] is None:
        return unknown('capture_generation_unavailable')
    if nearest_measurement is None:
        check_budget('before_nearest_surface_focus_meshes')
        started = time.perf_counter_ns()
        left, right = _meshes_from_objects(
            (mesh['vertices'], mesh['faces'], (obj['host_id'], obj['instance_id']), obj['object_name'])
            for obj, mesh in zip(objects, rows, strict=True))
        stages['nearest_surface_mesh_preparation'] = _interval(started)

        check_budget('before_nearest_surface_focus_measurement')
        started = time.perf_counter_ns()
        diagnostics = {}
        measured = _surface_pair_measurement(
            left, right, cache, check_budget, source=captured['source'], diagnostics=diagnostics,
            witness_capture={
                'document_epoch': binding['document_epoch'], 'capture_state': binding['capture_state'],
                'ordered_geometry_sha256': ordered_sha,
            })
        stages['nearest_surface_measurement'] = _interval(started)
        work.update(surface_pair_count=diagnostics['surface_pair_count'],
                    surface_pair_cache_hit=diagnostics['surface_pair_cache_hit'])
    else:
        if nearest_measurement[:3] != (objects[0]['host_id'], objects[1]['host_id'], ordered_sha):
            raise ValueError('task_focus_nearest_measurement_binding_mismatch')
        measured = nearest_measurement[3]
        work['task_focus_rank_witness_reused'] = True
    check_budget('after_nearest_surface_focus_measurement')

    distance = measured['distance_m']
    if (measured['measurement_valid'] is not True or type(distance) not in (float, int)
            or not math.isfinite(distance) or distance < 0):
        return unknown(measured.get('reason') or 'nearest_surface_measurement_unavailable')
    exact = measured.get('exact_witness_triangles')
    if exact is None:
        indices = measured.get('witness_triangle_indices')
        points = [measured['point_a_world'], measured['point_b_world']]
        encoding = 'binary64_world_m'
    else:
        indices, points = exact['indices'], exact['points_m']
        encoding = 'rational_world_m'
    if (measured['witness_status'] != 'measured' or not isinstance(indices, (list, tuple))
            or len(indices) != 2 or any(type(i) is not int or not 0 <= i < len(mesh['faces'])
                                        for i, mesh in zip(indices, rows, strict=True))
            or not isinstance(points, (list, tuple)) or len(points) != 2
            or any(not isinstance(point, (list, tuple)) or len(point) != 3 for point in points)):
        return unknown(measured.get('witness_reason') or 'nearest_surface_witness_source_unavailable')

    primary = indices[0]
    a, b, c = (vector(rows[0]['vertices'][vertex]) for vertex in rows[0]['faces'][primary])
    normal = _unit_exact_normal(cross(subtract(b, a), subtract(c, a)))
    if normal is None:
        return unknown('nearest_surface_target_triangle_degenerate')
    witness = {
        'scope': 'one_current_triangle_per_endpoint_non_exhaustive', 'index_domain': SOURCE_INDEX_DOMAIN,
        'ordered_geometry_sha256': ordered_sha, 'point_encoding': encoding,
    }
    for label, obj, index, point in zip(('a', 'b'), objects, indices, points, strict=True):
        witness[label] = {'host_id': obj['host_id'], 'instance_id': obj['instance_id'],
                          'source_triangle_index': index, 'point_m': point}
    component = _nearest_surface_component(captured, binding, object_index, objects[1], ordered_sha,
                                           primary, distance, work, stages, check_budget)
    task.update(source_triangle_indices=[primary], primary_source_triangle_index=primary,
                front_normal_world=normal, nearest_surface={
                    'status': 'measured', 'distance_m': distance, 'method': measured['method'], 'witness': witness,
                    'component': component,
                })
    return task


def _focus_side_directions(normal, scene_eye, *, prefix='SIDE', tangent_scale=1.):
    # The least-aligned world axis gives a stable, nonsingular basis.
    # A unit tangent offset gives the original 45-degree ring.
    normal = np.asarray(normal)
    axis = np.eye(3)[np.argmin(np.abs(normal))]
    tangent = axis - normal * np.dot(normal, axis)
    tangent /= np.linalg.norm(tangent)
    bitangent = np.cross(normal, tangent)
    diagonal = math.sqrt(.5)
    headings = ((1, 0), (diagonal, diagonal), (0, 1), (-diagonal, diagonal),
                (-1, 0), (-diagonal, -diagonal), (0, -1), (diagonal, -diagonal))
    directions = []
    for i, (x, y) in enumerate(headings):
        direction = normal + (tangent_scale * x) * tangent + (tangent_scale * y) * bitangent
        if np.linalg.norm(direction / np.linalg.norm(direction) - scene_eye) > 1e-12:
            directions.append((f'{prefix}_{i}', direction.tolist()))
    return directions


def _aperture_boundary_loops(mesh, boundary, check_budget):
    """Yield simple index cycles with the opposite vertex of each incident face."""
    neighbours = {}
    for a, b in boundary:
        neighbours.setdefault(a, []).append(b)
        neighbours.setdefault(b, []).append(a)
    visited = set()
    for start in sorted(neighbours):
        if start in visited:
            continue
        check_budget('focus_aperture_boundary_component')
        component, pending = {start}, [start]
        while pending:
            for vertex in neighbours[pending.pop()]:
                if vertex not in component:
                    component.add(vertex)
                    pending.append(vertex)
        visited.update(component)
        if not 3 <= len(component) <= _FOCUS_APERTURE_LOOP_LIMIT or any(
                len(neighbours[vertex]) != 2 for vertex in component):
            continue
        loop, exterior = [start], []
        prev, vertex = start, min(neighbours[start])
        while vertex != start:
            loop.append(vertex)
            exterior.append(boundary[tuple(sorted((prev, vertex)))])
            following = next(v for v in neighbours[vertex] if v != prev)
            prev, vertex = vertex, following
        exterior.append(boundary[tuple(sorted((prev, start)))])
        yield loop, mesh.vertices[loop], mesh.vertices[exterior]


def _aperture_interior_points(boundary, exterior):
    """Find a few interior points of a planar opening with an exterior face ring."""
    base = boundary[0]
    local = boundary - base
    scale = np.max(np.abs(local))
    if scale <= 0:
        return []
    local /= scale
    outside = (exterior - base) / scale
    normal = np.sum(np.cross(local, np.roll(local, -1, axis=0)), axis=0)
    drop = int(np.argmax(np.abs(normal)))
    if abs(normal[drop]) < 1e-10:
        return []
    normal /= abs(normal[drop])
    if np.any(np.abs(local @ normal) > 1e-6) or np.any(np.abs(outside @ normal) > 1e-6):
        return []

    axes = sorted((i for i in range(3) if i != drop), key=lambda i: -np.ptp(local[:, i]))
    start = local[:, axes]
    end = np.roll(start, -1, axis=0)
    edge = end - start
    squared = np.sum(edge * edge, axis=1)
    epsilon = 1e-10
    if np.any(squared < epsilon ** 2):
        return []
    twice_area = np.sum(start[:, 0] * end[:, 1] - start[:, 1] * end[:, 0])
    exterior_delta = outside[:, axes] - start
    exterior_side = edge[:, 0] * exterior_delta[:, 1] - edge[:, 1] * exterior_delta[:, 0]
    if np.any(np.sign(twice_area) * exterior_side >= -epsilon):
        # An ordinary sheet perimeter has its incident faces on the inside.
        return []

    delta = start[None, :, :] - start[:, None, :]
    side = edge[:, None, 0] * delta[:, :, 1] - edge[:, None, 1] * delta[:, :, 0]
    next_side = np.roll(side, -1, axis=1)
    straddles = ((np.minimum(side, next_side) <= epsilon)
                 & (np.maximum(side, next_side) >= -epsilon))
    low, high = np.minimum(start, end), np.maximum(start, end)
    overlap = (np.maximum(low[:, None, :], low[None, :, :])
               <= np.minimum(high[:, None, :], high[None, :, :]) + epsilon).all(axis=2)
    crossing = np.triu(straddles & straddles.T & overlap, k=2)
    crossing[0, -1] = False
    if crossing.any():
        return []

    levels = np.unique(start[:, 1])
    samples = []
    for middle in (levels[:-1] + levels[1:]) * .5:
        crosses = (start[:, 1] > middle) != (end[:, 1] > middle)
        intersections = np.sort(start[crosses, 0] + edge[crosses, 0] *
            ((middle - start[crosses, 1]) / edge[crosses, 1]))
        if len(intersections) % 2:
            return []
        for left, right in intersections.reshape(-1, 2):
            if right - left <= 2 * epsilon:
                continue
            for part in (.5, .25, .75):
                point = np.array([left + part * (right - left), middle])
                distance = point - start
                projection = np.clip(np.sum(distance * edge, axis=1) / squared, 0., 1.)
                residual = distance - projection[:, None] * edge
                clearance = float(np.min(np.sum(residual * residual, axis=1))) ** .5
                if clearance > epsilon:
                    samples.append((clearance, point))

    chosen = []
    result = []
    for clearance, point in sorted(samples, key=lambda row: -row[0]):
        if any(np.linalg.norm(point - previous) <= radius for radius, previous in chosen):
            continue
        chosen.append((clearance, point))
        point_plane = np.zeros(3)
        point_plane[axes] = point
        point_plane[drop] = -np.dot(point, normal[axes]) / normal[drop]
        result.append((clearance * scale, base + point_plane * scale))
        if len(chosen) == 3:
            break
    return result


def _focus_aperture_directions(prepared, normal, mask, old_poses, face_count, work, check_budget):
    if face_count > _FOCUS_APERTURE_FACE_LIMIT:
        work['state'] = 'geometry_limit'
        return []
    vertices = prepared.region_mesh.vertices
    target = (vertices / len(vertices)).sum(axis=0)
    proposals = []
    for index, (mesh, visible) in enumerate(zip(prepared.meshes, mask, strict=True)):
        if not visible:
            continue
        incidence = {}
        for offset in range(0, len(mesh.faces), 128):
            check_budget('focus_aperture_edges')
            block = mesh.faces[offset:offset + 128]
            work['scanned_faces'] += len(block)
            for a, b, c in block.tolist():
                for i, j, opposite in ((a, b, c), (b, c, a), (c, a, b)):
                    key = (min(i, j), max(i, j))
                    count, _ = incidence.get(key, (0, None))
                    incidence[key] = (count + 1, opposite)
        boundary = {edge: other for edge, (count, other) in incidence.items() if count == 1}
        work['boundary_edges'] += len(boundary)
        if work['boundary_edges'] > _FOCUS_APERTURE_EDGE_LIMIT:
            work['state'] = 'boundary_limit'
            return []
        if any(count > 2 or edge[0] == edge[1] for edge, (count, _) in incidence.items()):
            continue
        for indices, loop, exterior in _aperture_boundary_loops(mesh, boundary, check_budget):
            work['loops'] += 1
            try:
                with np.errstate(over='raise', invalid='raise', divide='raise'):
                    for clearance, point in _aperture_interior_points(loop, exterior):
                        direction = point - target
                        maximum = np.max(np.abs(direction))
                        if maximum <= 0:
                            continue
                        unit = direction / maximum
                        unit /= np.linalg.norm(unit)
                        if np.dot(unit, normal) <= 1e-8:
                            continue
                        proposals.append((clearance / maximum, unit, index, indices, point))
            except FloatingPointError:
                continue
    existing = [np.asarray(pose['target_to_eye_unit']) for pose in old_poses]
    directions = []
    for _, unit, index, indices, point in sorted(proposals, key=lambda row: -row[0]):
        if any(np.linalg.norm(unit - pose) <= 1e-12 for pose in existing):
            continue
        name = f'APERTURE_{len(directions)}'
        directions.append((name, unit.tolist()))
        existing.append(unit)
        work['candidates'][name] = {'object_index': index, 'boundary_vertex_indices': indices,
                                    'point_world_m': point.tolist()}
        if len(directions) == _FOCUS_APERTURE_VIEW_LIMIT:
            break
    work['state'] = 'proposed' if directions else 'no_supported_opening'
    return directions


@dataclass
class _ThickApertureRim:
    patch: int
    indices: list
    points: np.ndarray
    normal: np.ndarray
    side_faces: set


def _thick_rim_normal(points, exterior):
    # Validate a convex hole against the actual incident triangles. Outer
    # patch perimeters have their incident triangles inside instead.
    base = points[0]
    local = points - base
    extent = np.max(np.abs(local))
    if extent <= 0:
        return None
    local /= extent
    ring = (exterior - base) / extent
    normal = np.sum(np.cross(local, np.roll(local, -1, axis=0)), axis=0)
    length = np.linalg.norm(normal)
    if length <= 1e-10:
        return None
    normal /= length
    if np.any(np.abs(local @ normal) > 1e-6) or np.any(np.abs(ring @ normal) > 1e-6):
        return None
    edge = np.roll(local, -1, axis=0) - local
    if np.any(np.linalg.norm(edge, axis=1) < 1e-10):
        return None
    exterior_side = np.cross(edge, ring - local) @ normal
    vertex_side = np.cross(edge[:, None, :], local[None, :, :] - local[:, None, :]) @ normal
    # A tessellated straight rim may have intermediate vertices rounded
    # slightly inboard or outboard by the evaluated mesh format.
    if np.any(exterior_side >= -1e-10) or np.any(vertex_side < -1e-6):
        return None
    return normal


def _thick_mouth_pairs(mesh, stats, check_budget, *, with_wall_faces=False):
    """Find two convex cap rims joined by one intervening shell component."""
    faces = mesh.faces
    incidence = {}
    for offset in range(0, len(faces), 128):
        check_budget('focus_thick_aperture_edges')
        block = faces[offset:offset + 128]
        stats['scanned_faces'] += len(block)
        stats['scanned_edges'] += 3 * len(block)
        for row, (a, b, c) in enumerate(block.tolist(), offset):
            for i, j, other in ((a, b, c), (b, c, a), (c, a, b)):
                incidence.setdefault((min(i, j), max(i, j)), []).append((row, other))
    if any(i == j or len(rows) != 2 for (i, j), rows in incidence.items()):
        return []
    delta = mesh.vertices[faces[:, 1:]] - mesh.vertices[faces[:, :1]]
    scale = np.max(np.abs(delta), axis=(1, 2))
    if np.any(scale <= 0):
        return []
    delta /= scale[:, None, None]
    normals = np.cross(delta[:, 0], delta[:, 1])
    lengths = np.linalg.norm(normals, axis=1)
    if np.any(lengths <= 1e-10):
        return []
    normals /= lengths[:, None]
    adjacency = [[] for _ in faces]
    flat = [[] for _ in faces]
    creases = []
    for edge, ((a, oa), (b, ob)) in incidence.items():
        adjacency[a].append(b)
        adjacency[b].append(a)
        if abs(np.dot(normals[a], normals[b])) >= 1. - 1e-12:
            flat[a].append(b)
            flat[b].append(a)
        else:
            creases.append((edge, a, b, oa, ob))
    stats['crease_edges'] += len(creases)
    if stats['crease_edges'] > _FOCUS_THICK_CREASE_LIMIT:
        stats['state'] = 'crease_limit'
        return []

    def components(graph, excluded):
        labels = {}
        for start in range(len(graph)):
            if start in labels or start in excluded:
                continue
            check_budget('focus_thick_aperture_components')
            labels[start] = start
            pending = [start]
            visited = 0
            while pending:
                if visited % 128 == 0:
                    check_budget('focus_thick_aperture_component_faces')
                visited += 1
                for other in graph[pending.pop()]:
                    if other not in labels and other not in excluded:
                        labels[other] = start
                        pending.append(other)
        return labels

    patch = components(flat, set())
    borders = {}
    opposite = {}
    for edge, a, b, oa, ob in creases:
        if patch[a] == patch[b]:
            continue
        for face, other, exterior in ((a, b, oa), (b, a, ob)):
            borders.setdefault(patch[face], {})[edge] = exterior
            opposite.setdefault(patch[face], {})[edge] = other
    rims = []
    for label, boundary in borders.items():
        for indices, points, exterior in _aperture_boundary_loops(mesh, boundary, check_budget):
            normal = _thick_rim_normal(points, exterior)
            if normal is None:
                continue
            stats['rims'] += 1
            if stats['rims'] > _FOCUS_THICK_RIM_LIMIT:
                stats['state'] = 'rim_limit'
                return []
            others = opposite[label]
            side_faces = {others[tuple(sorted((a, b)))]
                          for a, b in zip(indices, indices[1:] + indices[:1])}
            rims.append(_ThickApertureRim(label, indices, points, normal, side_faces))
    if len(rims) < 2:
        return []
    cap_labels = {rim.patch for rim in rims}
    walls = components(adjacency, {face for face, label in patch.items() if label in cap_labels})
    joined = {}
    for rim in rims:
        component_ids = {walls.get(face) for face in rim.side_faces}
        if len(component_ids) == 1 and None not in component_ids:
            joined.setdefault(component_ids.pop(), []).append(rim)
    pairs = []
    wall_rows = {}
    if with_wall_faces:
        for face, component in walls.items():
            wall_rows.setdefault(component, []).append(face)
    for component, rims in joined.items():
        if len(rims) == 2 and rims[0].patch != rims[1].patch:
            pair = tuple(rims)
            pairs.append((*pair, wall_rows[component]) if with_wall_faces else pair)
    return pairs


def _thick_aperture_overlap(first, second, target):
    """Project both mouth polygons from the target onto one common ray plane."""
    plane = first.normal
    if abs(np.dot(plane, second.normal)) < 1. - 1e-12:
        return []
    a, b = first.points - target, second.points - target
    extent = max(np.max(np.abs(a)), np.max(np.abs(b)))
    if extent <= 0:
        return []
    a /= extent
    b /= extent
    if np.dot(a[0], plane) < 0:
        plane = -plane
    depth_a, depth_b = a @ plane, b @ plane
    if min(np.min(depth_a), np.min(depth_b)) <= 1e-8:
        return []
    if np.max(depth_a) > np.max(depth_b):
        first, second, a, b, depth_a, depth_b = second, first, b, a, depth_b, depth_a
    if np.min(depth_b) - np.max(depth_a) <= 1e-6:
        return []
    edge = a[1] - a[0]
    tangent = edge - np.dot(edge, plane) * plane
    tangent /= np.linalg.norm(tangent)
    basis = np.column_stack((tangent, np.cross(plane, tangent)))
    depth = float(np.mean(depth_a))

    def projected(points, heights):
        polygon = tuple(map(tuple, ((points @ basis) * (depth / heights[:, None])).tolist()))
        return polygon if signed_area(polygon) > 0 else polygon[::-1]

    first_polygon, second_polygon = projected(a, depth_a), projected(b, depth_b)
    low = np.maximum(np.min(first_polygon, axis=0), np.min(second_polygon, axis=0))
    high = np.minimum(np.max(first_polygon, axis=0), np.max(second_polygon, axis=0))
    if np.any(high <= low):
        return []
    rectangle = ((low[0], low[1]), (high[0], low[1]), (high[0], high[1]), (low[0], high[1]))
    # Intersect all actual oriented rim half-planes even for a near-collinear
    # vertex whose rounding makes the original loop slightly concave.
    shared = clip_convex(clip_convex(rectangle, first_polygon), second_polygon)
    area = signed_area(shared)
    if area <= 1e-12:
        return []
    corners = np.asarray(shared)
    centre = np.mean(corners, axis=0)
    first_corner = corners[np.argmax(np.linalg.norm(corners - centre, axis=1))]
    second_corner = corners[np.argmax(np.linalg.norm(corners - first_corner, axis=1))]
    result = []
    for xy in (centre, (centre + first_corner) / 2., (centre + second_corner) / 2.):
        ray = depth * plane + basis @ xy
        ray /= np.linalg.norm(ray)
        points = [target + ray * (np.dot(rim.points[0] - target, rim.normal) / np.dot(ray, rim.normal))
                  for rim in (first, second)]
        result.append((area / depth ** 2, ray, first, second, *points))
    return result


def _focus_thick_aperture_directions(prepared, normal, mask, poses, face_count, stats, check_budget,
                                     *, channels=None):
    if face_count > _FOCUS_APERTURE_FACE_LIMIT:
        stats['state'] = 'geometry_limit'
        return []
    vertices = prepared.region_mesh.vertices
    target = (vertices / len(vertices)).sum(axis=0)
    proposals = []
    for index, (mesh, visible) in enumerate(zip(prepared.meshes, mask, strict=True)):
        if not visible:
            continue
        try:
            with np.errstate(over='raise', invalid='raise', divide='raise'):
                pairs = _thick_mouth_pairs(mesh, stats, check_budget, with_wall_faces=channels is not None)
                if stats['state'] in ('crease_limit', 'rim_limit'):
                    return []
                stats['mouth_pairs'] += len(pairs)
                for pair in pairs:
                    check_budget('focus_thick_aperture_projection')
                    samples = _thick_aperture_overlap(*pair[:2], target)
                    stats['compatible_pairs'] += bool(samples)
                    proposals.extend((*proposal, index) for proposal in samples)
                    if samples and channels is not None:
                        channels.append((index, *pair))
        except FloatingPointError:
            continue
    directions = []
    existing = [np.asarray(pose['target_to_eye_unit']) for pose in poses]
    for _, ray, near, far, near_point, far_point, index in sorted(proposals, key=lambda item: -item[0]):
        if np.dot(ray, normal) <= 1e-8 or any(np.linalg.norm(ray - eye) <= 1e-12 for eye in existing):
            continue
        name = f'THICK_APERTURE_{len(directions)}'
        directions.append((name, ray.tolist()))
        existing.append(ray)
        stats['candidates'][name] = {'object_index': index, 'near_vertex_indices': near.indices,
                                     'far_vertex_indices': far.indices, 'near_point_world_m': near_point.tolist(),
                                     'far_point_world_m': far_point.tolist()}
        if len(directions) == _FOCUS_APERTURE_VIEW_LIMIT:
            break
    if directions:
        stats['state'] = 'proposed'
    else:
        stats['state'] = 'no_shared_projection' if stats['mouth_pairs'] else 'no_supported_mouth_pair'
    stats['proposed_directions'] = len(directions)
    return directions


def _probe_thick_aperture(prepared, normal, mask, poses, face_count, bounds, stats, probe, check_budget,
                          *, channels=None):
    started = time.perf_counter_ns()
    check_budget('focus_before_thick_aperture_proposal')
    directions = _focus_thick_aperture_directions(prepared, normal, mask, poses, face_count, stats,
                                                  check_budget, channels=channels)
    stats['proposal_ns'] = time.perf_counter_ns() - started
    check_budget('focus_after_thick_aperture_proposal')
    if not directions:
        return {}
    started = time.perf_counter_ns()
    try:
        cameras = _observation_target_cameras(prepared.region_mesh.vertices.tolist(), bounds,
                                              directions=directions)['views']
    except BlenderHostError:
        stats['state'] = 'camera_unavailable'
        votes = {}
    else:
        votes = probe(cameras)
        poses.extend(cameras)
        stats['state'] = 'sampled' if len(votes) == len(cameras) else 'probe_incomplete'
    stats['probe_ns'] = time.perf_counter_ns() - started
    stats['probe_views'] = len(votes)
    stats['probe_samples'] = len(votes) * _SPARSE_GRID_SIZE ** 2
    return votes


def _channel_section(vertices, triangles, axis, heights, level, check_budget):
    """Recover one bounded cycle from the actual connected wall triangles."""
    tolerance = 1e-6
    neighbours = {}
    points = {}
    for ordinal, face in enumerate(triangles.tolist()):
        if ordinal % 128 == 0:
            check_budget('focus_channel_throat_slice_faces')
        offsets = heights[face] - level
        on_plane = np.abs(offsets) <= tolerance
        if on_plane.all():
            return None
        segment = {}
        for i, j in ((0, 1), (1, 2), (2, 0)):
            a, b = face[i], face[j]
            if on_plane[i]:
                segment[(a, a)] = vertices[a] - offsets[i] * axis
            if not on_plane[i] and not on_plane[j] and (offsets[i] > 0) != (offsets[j] > 0):
                lo, hi = sorted((a, b))
                ratio = (level - heights[lo]) / (heights[hi] - heights[lo])
                segment[(lo, hi)] = vertices[lo] + ratio * (vertices[hi] - vertices[lo])
        if len(segment) == 2:
            a, b = segment
            neighbours.setdefault(a, set()).add(b)
            neighbours.setdefault(b, set()).add(a)
            points.update(segment)
        if len(points) > _FOCUS_APERTURE_LOOP_LIMIT:
            return None
    if len(points) < 3 or any(len(adjacent) != 2 for adjacent in neighbours.values()):
        return None
    start = min(points)
    ordered = [start]
    previous, current = start, min(neighbours[start])
    while current != start:
        ordered.append(current)
        new = next(v for v in neighbours[current] if v != previous)
        previous, current = current, new
    if len(ordered) != len(points):
        return None
    return [list(edge) for edge in ordered], np.asarray([points[key] for key in ordered])


def _channel_boundary_kernel(boundaries, shared, check_budget):
    """Clip the common ray plane to the strict interior of every true edge."""
    tolerance = 1e-10
    halfplanes = []
    for boundary in boundaries:
        check_budget('focus_channel_throat_kernel_boundary')
        flat = np.asarray(boundary)
        if not np.isfinite(flat).all():
            return None
        offset = flat[0]
        extent = np.max(np.ptp(flat, axis=0))
        if extent <= 0 or extent <= np.max(np.abs(flat)) * 1e-12:
            return None
        start = (flat - offset) / extent
        end = np.roll(start, -1, axis=0)
        edges = end - start
        if signed_area(tuple(map(tuple, start))) <= tolerance or np.any(
                np.linalg.norm(edges, axis=1) <= tolerance):
            return None

        # Consecutive sides may meet at a collinear vertex but cannot double back.
        previous = np.roll(edges, 1, axis=0)
        turn = previous[:, 0] * edges[:, 1] - previous[:, 1] * edges[:, 0]
        if np.any((np.abs(turn) <= tolerance) & (np.sum(previous * edges, axis=1) <= 0)):
            return None
        # Require a separating box axis or line for every non-adjacent pair.
        # Crossings, touches and numerically ambiguous contacts cannot qualify.
        delta = start[None, :, :] - start[:, None, :]
        side = edges[:, None, 0] * delta[:, :, 1] - edges[:, None, 1] * delta[:, :, 0]
        far_side = np.roll(side, -1, axis=1)
        line_separated = ((side > tolerance) & (far_side > tolerance)) | (
            (side < -tolerance) & (far_side < -tolerance))
        low, high = np.minimum(start, end), np.maximum(start, end)
        box_separated = np.any(low[None, :, :] - high[:, None, :] > tolerance, axis=2)
        separated = line_separated | line_separated.T | box_separated | box_separated.T
        a, b = np.triu_indices(len(boundary), k=2)
        if not np.all(separated[a, b] | ((a == 0) & (b == len(boundary) - 1))):
            return None

        halfplanes.append((offset, extent, start, edges))
        for vertex, edge in zip(start, edges, strict=True):
            if not shared:
                break
            delta = (np.asarray(shared) - offset) / extent - vertex
            inside = edge[0] * delta[:, 1] - edge[1] * delta[:, 0]
            shared = clip_halfspace(shared, inside - tolerance)
    if shared:
        corners = np.asarray(shared)
        if not np.isfinite(corners).all():
            return None
        for offset, extent, start, edges in halfplanes:
            delta = ((corners - offset) / extent)[None, :, :] - start[:, None, :]
            inside = edges[:, None, 0] * delta[:, :, 1] - edges[:, None, 1] * delta[:, :, 0]
            if not np.isfinite(inside).all() or np.any(inside <= tolerance / 2):
                return None
    return shared


def _channel_projected_region(polygons, axis, depth, *, path, check_budget, empty_kernel=None):
    """Intersect the interior half-planes of the ordered channel sections."""
    edge = polygons[0][1] - polygons[0][0]
    tangent = edge - np.dot(edge, axis) * axis
    tangent /= np.linalg.norm(tangent)
    basis = np.column_stack((tangent, np.cross(axis, tangent)))
    projected = []
    concave_sections = []
    for index, polygon in enumerate(polygons):
        heights = polygon @ axis
        if not np.isfinite(heights).all() or np.any(heights <= 0):
            return basis, None
        flat = (polygon @ basis) * (depth / heights[:, None])
        if not np.isfinite(flat).all():
            return basis, None
        boundary = tuple(map(tuple, flat.tolist()))
        area = signed_area(boundary)
        if abs(area) <= 1e-12:
            return basis, ()
        if area < 0:
            flat = flat[::-1]
            boundary = boundary[::-1]
        delta = flat[None, :, :] - flat[:, None, :]
        edges = np.roll(flat, -1, axis=0) - flat
        side = edges[:, None, 0] * delta[:, :, 1] - edges[:, None, 1] * delta[:, :, 0]
        extent = np.max(np.ptp(flat, axis=0))
        if np.any(side < -1e-6 * extent ** 2):
            if index in (0, len(polygons) - 1):
                return basis, ()
            concave_sections.append(index - 1)
        projected.append(boundary)
    low = np.max([np.min(p, axis=0) for p in projected], axis=0)
    high = np.min([np.max(p, axis=0) for p in projected], axis=0)
    if np.any(high <= low):
        return basis, ()
    shared = ((low[0], low[1]), (high[0], low[1]), (high[0], high[1]), (low[0], high[1]))
    if concave_sections:
        path.update(projection_rule='ordered_boundary_kernel', concave_sections=concave_sections)
        shared = _channel_boundary_kernel(projected, shared, check_budget)
        if shared == () and empty_kernel is not None:
            empty_kernel.extend(projected)
    else:
        for boundary in projected:
            shared = clip_convex(shared, boundary)
    return basis, shared


@dataclass
class _SideChannelInput:
    channel_path_index: int
    near: _ThickApertureRim
    far: _ThickApertureRim
    rows: list
    axis: np.ndarray
    levels_world: list
    projected_sections: list


def _channel_refinement_meter(work, key):
    for meter in work:
        meter[key] += 1


def _channel_flat_disk(centre, boundary, work, check_budget):
    """Prove one planar turn of disjoint sectors around the centre."""
    rays = [subtract(point, centre) for point in boundary]
    start, second = rays[:2]
    normal = cross(start, second)
    if not any(normal):
        return False
    previous = start
    in_second_half = False
    wraps = 0
    for index, ray in enumerate(rays[1:] + rays[:1]):
        if index % 8 == 0:
            check_budget('focus_channel_planar_fan_spokes')
        _channel_refinement_meter(work, 'spokes_checked')
        if dot(normal, ray) or dot(normal, cross(previous, ray)) <= 0:
            return False
        side = dot(normal, cross(start, ray))
        second_half = side < 0 or (side == 0 and dot(start, ray) < 0)
        # Strict positive turns each cover less than half a rotation.
        # Only a transition out of the second half crosses the starting ray.
        if in_second_half and not second_half:
            wraps += 1
            if wraps > 1:
                return False
        previous, in_second_half = ray, second_half
    check_budget('focus_after_channel_planar_fan')
    return wraps == 1


def _channel_crease_checks(meter):
    return meter.get('spokes_checked', 0) + meter.get('half_plane_checks', 0)


def _channel_straight_crease(centre, boundary, work, planar_work, check_budget):
    """Find two exact, disjoint planar half fans with one straight shared edge."""
    _channel_refinement_meter(work, 'candidate_fans')
    count = len(boundary)
    # Each wedge needs a normal and at most count-2 interior spokes need a
    # half-plane check. Both proofs share the existing cumulative allowance.
    projected_checks = _channel_crease_checks(work[1]) + 2 * count - 2
    if (projected_checks > _FOCUS_CHANNEL_REFINEMENT_CREASE_CHECK_LIMIT
            or projected_checks + planar_work['spokes_checked'] > _FOCUS_CHANNEL_REFINEMENT_FAN_SPOKE_LIMIT):
        _channel_refinement_meter(work, 'work_limit_rejections')
        return None
    check_budget('focus_before_channel_straight_crease')
    rays = [subtract(point, centre) for point in boundary]
    normals = []
    for index, (a, b) in enumerate(zip(rays, rays[1:] + rays[:1], strict=True)):
        if index % 8 == 0:
            check_budget('focus_channel_straight_crease_spokes')
        _channel_refinement_meter(work, 'spokes_checked')
        normal = cross(a, b)
        if not any(normal):
            return None
        normals.append(normal)
    transitions = [i for i, normal in enumerate(normals)
                   if any(cross(normals[i - 1], normal)) or dot(normals[i - 1], normal) <= 0]
    if len(transitions) != 2:
        return None
    first, second = transitions
    a, b = rays[first], rays[second]
    if any(cross(a, b)) or dot(a, b) >= 0 or not any(cross(normals[first], normals[second])):
        return None
    for start, stop in ((first, second), (second, first + count)):
        check_budget('focus_channel_straight_crease_half_planes')
        normal = normals[start]
        for i in range(start + 1, stop):
            _channel_refinement_meter(work, 'half_plane_checks')
            # Wedge normals agree within this run. The strict half-plane
            # test also rules out revisiting any angular sector in that run.
            ray = rays[i % count]
            if dot(normal, ray) or dot(normal, cross(rays[start], ray)) <= 0:
                return None
    check_budget('focus_after_channel_straight_crease')
    _channel_refinement_meter(work, 'certified_fans')
    return first, second


def _channel_star_refinement(vertices, vertex, fan, wall_rows, exact, *, fan_work=None, crease_state=None,
                             check_budget=None):
    """Prove an exact planar insertion or a two-face straight-edge subdivision."""
    if len(fan) < 3:
        return None
    if len(fan) >= 5:
        if fan_work is None:
            return None
        _channel_refinement_meter(fan_work, 'candidate_fans')
        if len(fan) > _FOCUS_CHANNEL_REFINEMENT_FAN_LIMIT:
            _channel_refinement_meter(fan_work, 'valence_limit_rejections')
            return None
        crease_checks = _channel_crease_checks(crease_state[1].get('straight_crease', {})) if crease_state else 0
        if fan_work[1]['spokes_checked'] + crease_checks + len(fan) > _FOCUS_CHANNEL_REFINEMENT_FAN_SPOKE_LIMIT:
            _channel_refinement_meter(fan_work, 'spoke_limit_rejections')
            return None
        check_budget('focus_before_channel_planar_fan')
    if any(row not in wall_rows for row, _, _ in fan):
        return None
    successor = {a: b for _, a, b in fan}
    if len(successor) != len(fan) or successor.keys() != set(successor.values()):
        return None
    ring = [min(successor)]
    while len(ring) < len(fan):
        following = successor[ring[-1]]
        if following in ring:
            return None
        ring.append(following)
    if successor[ring[-1]] != ring[0] or vertex in ring:
        return None

    def point(index):
        if index not in exact:
            value = vector(vertices[index].tolist())
            bounded = all(max(q.numerator.bit_length(), q.denominator.bit_length())
                          <= _FOCUS_CHANNEL_REFINEMENT_COORDINATE_BITS for q in value)
            exact[index] = value if bounded else None
        return exact[index]

    centre, *boundary = [point(i) for i in (vertex, *ring)]
    if centre is None or any(p is None for p in boundary) or len(set(boundary)) != len(boundary):
        return None
    if len(ring) == 3:
        a, b, c = boundary
        normal = cross(subtract(b, a), subtract(c, a))
        if not any(normal) or dot(normal, subtract(centre, a)):
            return None
        if not all(dot(normal, cross(subtract(y, x), subtract(centre, x))) > 0
                   for x, y in zip(boundary, boundary[1:] + boundary[:1], strict=True)):
            return None
        kind = 'triangle_interior'
    elif len(ring) == 4:
        kind = None
        for offset in (0, 1):
            a, b, c, d = boundary[offset:] + boundary[:offset]
            ca, cc = subtract(a, centre), subtract(c, centre)
            if any(cross(ca, cc)) or dot(ca, cc) >= 0:
                continue
            first = cross(subtract(b, a), subtract(c, a))
            second = cross(subtract(d, c), subtract(a, c))
            if any(first) and any(second) and (any(cross(first, second)) or dot(first, second) > 0):
                kind = 'straight_edge'
                ring = ring[offset:] + ring[:offset]
                break
        if kind is None:
            return None
    else:
        if _channel_flat_disk(centre, boundary, fan_work, check_budget):
            _channel_refinement_meter(fan_work, 'certified_fans')
            return dict(vertex_index=vertex, kind='planar_fan', angular_wraps=1, ring_vertex_indices=ring,
                        face_source_triangle_indices=[row for row, _, _ in fan])
        if crease_state is None:
            return None
        work = tuple(meter.setdefault('straight_crease', dict.fromkeys(_FOCUS_CHANNEL_STRAIGHT_CREASE_METERS, 0))
                     for meter in crease_state)
        split = _channel_straight_crease(centre, boundary, work, fan_work[1], check_budget)
        if split is None:
            return None
        first, second = split
        face_after = {a: row for row, a, _ in fan}
        ordered = [face_after[v] for v in ring]
        return dict(vertex_index=vertex, kind='straight_crease_fan', ring_vertex_indices=ring,
                    face_source_triangle_indices=[row for row, _, _ in fan],
                    crease_vertex_indices=[ring[first], ring[second]],
                    half_fan_face_source_triangle_indices=[ordered[first:second], ordered[second:] + ordered[:first]])
    return dict(vertex_index=vertex, kind=kind, ring_vertex_indices=ring,
                face_source_triangle_indices=[row for row, _, _ in fan])


def _reduce_channel_stations(mesh, rows, used, heights, groups, scale, path, stats, check_budget):
    check_budget('focus_before_channel_section_reduction')
    report = dict(state='section_limit', raw_station_count=len(groups), retained_station_count=len(groups),
                  raw_distinct_height_count=sum(map(len, groups)), raw_heights_m=[], retained_heights_m=[],
                  removed_groups=[], faces_scanned=0, vertices_tested=0)
    path['section_reduction'] = report
    face_meter = 'section_reduction_faces_scanned'
    vertex_meter = 'section_reduction_vertices_tested'
    stats.setdefault(face_meter, 0)
    stats.setdefault(vertex_meter, 0)
    if stats[face_meter] + len(mesh.faces) > _FOCUS_CHANNEL_REFINEMENT_FACE_LIMIT:
        report['state'] = 'face_limit'
        return groups
    group_by_height = {height: group for group, values in enumerate(groups) for height in values}
    members = [[] for _ in groups]
    for vertex in used.tolist():
        group = group_by_height.get(heights[vertex])
        if group is not None:
            members[group].append(vertex)
    stars = {vertex: [] for vertices in members for vertex in vertices}
    if stats[vertex_meter] + len(stars) > _FOCUS_CHANNEL_REFINEMENT_VERTEX_LIMIT:
        report['state'] = 'vertex_limit'
        return groups

    # Include links from the entire object. A sidewall star cannot hide an
    # extra patch outside its proposed channel component at the same vertex.
    for offset in range(0, len(mesh.faces), 128):
        check_budget('focus_channel_section_reduction_faces')
        block = mesh.faces[offset:offset + 128]
        report['faces_scanned'] += len(block)
        stats[face_meter] += len(block)
        for row, (a, b, c) in enumerate(block.tolist(), offset):
            for v, x, y in ((a, b, c), (b, c, a), (c, a, b)):
                if v in stars:
                    stars[v].append((row, x, y))

    exact, proofs = {}, {}
    wall_rows = set(rows)
    for vertex, fan in stars.items():
        if report['vertices_tested'] % 16 == 0:
            check_budget('focus_channel_section_reduction_vertices')
        report['vertices_tested'] += 1
        stats[vertex_meter] += 1
        fan_work = None
        if len(fan) >= 5:
            fan_work = (report.setdefault('planar_fan', dict.fromkeys(_FOCUS_CHANNEL_PLANAR_FAN_METERS, 0)),
                        stats.setdefault('planar_fan', dict.fromkeys(_FOCUS_CHANNEL_PLANAR_FAN_METERS, 0)))
        proofs[vertex] = _channel_star_refinement(mesh.vertices, vertex, fan, wall_rows, exact,
                                                  fan_work=fan_work, crease_state=(report, stats),
                                                  check_budget=check_budget)
    retained = []
    for group, vertices in zip(groups, members, strict=True):
        depth_m = float(scale * np.mean(group))
        report['raw_heights_m'].append(depth_m)
        if vertices and all(proofs[vertex] is not None for vertex in vertices):
            report['removed_groups'].append(dict(height_m=depth_m, proofs=[proofs[vertex] for vertex in vertices]))
        else:
            retained.append(group)
            report['retained_heights_m'].append(depth_m)
    report['retained_station_count'] = len(retained)
    if not retained:
        report['state'] = 'no_interior_station'
    elif len(retained) <= _FOCUS_CHANNEL_SECTION_LIMIT:
        report['state'] = 'reduced'
    check_budget('focus_after_channel_section_reduction')
    return retained


def _channel_path(mesh, first, second, rows, target, path, stats, check_budget, side_inputs, rectangular_inputs):
    """Propose sight lines by clipping both mouths and every admitted interior cut."""
    triangles = mesh.faces[rows]
    used = np.unique(triangles)
    scale = np.max(np.abs(mesh.vertices[used] - target))
    if scale <= 0:
        return []
    vertices = (mesh.vertices - target) / scale
    axis = first.normal
    if np.dot(vertices[first.indices[0]], axis) < 0:
        axis = -axis
    heights = vertices @ axis
    if heights[first.indices[0]] > heights[second.indices[0]]:
        first, second = second, first
    low, high = np.max(heights[first.indices]), np.min(heights[second.indices])
    near_centre = float(np.mean(heights[first.indices]))
    path.update(near_vertex_indices=first.indices, far_vertex_indices=second.indices, normal_world=axis.tolist())
    tolerance = 1e-6
    if low <= tolerance or high - low <= 2 * tolerance or (
            np.min(heights[used]) < np.min(heights[first.indices]) - tolerance
            or np.max(heights[used]) > np.max(heights[second.indices]) + tolerance):
        return []
    groups = []
    for height in np.unique(heights[used]):
        if low + tolerance < height < high - tolerance:
            if groups and height - groups[-1][0] <= tolerance:
                groups[-1].append(height)
            else:
                groups.append([height])
    # Only the existing section overflow can pay for an exact refinement
    # proof. Geometry and the original face order stay intact for each cut.
    if len(groups) > _FOCUS_CHANNEL_SECTION_LIMIT:
        groups = _reduce_channel_stations(mesh, rows, used, heights, groups, scale, path, stats, check_budget)
    if not groups or len(groups) > _FOCUS_CHANNEL_SECTION_LIMIT:
        path['state'] = 'section_limit' if groups else 'no_interior_station'
        if groups and path['section_reduction']['state'] == 'section_limit':
            rectangular_inputs.append((len(stats['paths']) - 1, first, second, sorted(rows)))
        return []
    levels = [float(np.mean(group)) for group in groups]
    polygons = [vertices[first.indices]]
    for level in levels:
        check_budget('focus_channel_throat_slice')
        if stats['scanned_faces'] + len(triangles) > _FOCUS_CHANNEL_FACE_VISIT_LIMIT:
            stats['state'] = 'face_visit_limit'
            return []
        stats['scanned_faces'] += len(triangles)
        stats['section_planes'] += 1
        result = _channel_section(vertices, triangles, axis, heights, level, check_budget)
        if result is None:
            return []
        edges, polygon = result
        polygons.append(polygon)
        path['sections'].append({'plane_point_world_m': (target + scale * polygon[0]).tolist(),
                                 'boundary_source_edges': edges})
    polygons.append(vertices[second.indices])
    empty_kernel = []
    basis, shared = _channel_projected_region(polygons, axis, near_centre, path=path,
                                             check_budget=check_budget, empty_kernel=empty_kernel)
    if shared is None:
        return []
    area = signed_area(shared)
    if area <= 1e-12:
        path['state'] = 'no_shared_projection'
        if empty_kernel:
            side_inputs.append(_SideChannelInput(len(stats['paths']) - 1, first, second, sorted(rows),
                                                axis, [scale * level for level in levels], empty_kernel))
        return []
    path['state'] = 'compatible'
    corners = np.asarray(shared)
    centre = np.mean(corners, axis=0)
    end_a = corners[np.argmax(np.linalg.norm(corners - centre, axis=1))]
    end_b = corners[np.argmax(np.linalg.norm(corners - end_a, axis=1))]
    proposals = []
    for xy in (centre, (centre + end_a) / 2., (centre + end_b) / 2.):
        ray = near_centre * axis + basis @ xy
        ray /= np.linalg.norm(ray)
        ends = [(target + ray * (np.dot(rim.points[0] - target, rim.normal) / np.dot(ray, rim.normal))).tolist()
                for rim in (first, second)]
        section_points = [(target + ray * (scale * level / np.dot(ray, axis))).tolist() for level in levels]
        proposals.append((area / near_centre ** 2, ray, *ends, section_points))
    return proposals


def _probe_channel_throat(prepared, normal, poses, bounds, channels, stats, probe, check_budget,
                          side_inputs, rectangular_inputs):
    started = time.perf_counter_ns()
    check_budget('focus_before_channel_throat_proposal')
    stats['channels'] = len(channels)
    vertices = prepared.region_mesh.vertices
    target = (vertices / len(vertices)).sum(axis=0)
    proposals = []
    for index, first, second, rows in channels:
        path = dict(object_index=index, sections=[], state='unsupported_section')
        stats['paths'].append(path)
        try:
            with np.errstate(over='raise', invalid='raise', divide='raise'):
                found = _channel_path(prepared.meshes[index], first, second, rows, target, path, stats,
                                      check_budget, side_inputs, rectangular_inputs)
        except FloatingPointError:
            continue
        if stats['state'] == 'face_visit_limit':
            stats['proposal_ns'] = time.perf_counter_ns() - started
            return {}
        stats['compatible_channels'] += bool(found)
        proposals.extend((*row, len(stats['paths']) - 1) for row in found)
    directions = []
    existing = [np.asarray(pose['target_to_eye_unit']) for pose in poses]
    for _, ray, near, far, sections, path_id in sorted(proposals, key=lambda row: -row[0]):
        if np.dot(ray, normal) <= 1e-8 or any(np.linalg.norm(ray - eye) <= 1e-12 for eye in existing):
            continue
        name = f'CHANNEL_THROAT_{len(directions)}'
        directions.append((name, ray.tolist()))
        existing.append(ray)
        stats['candidates'][name] = dict(path_index=path_id, object_index=stats['paths'][path_id]['object_index'],
                                         near_point_world_m=near, far_point_world_m=far,
                                         section_points_world_m=sections)
        if len(directions) == _FOCUS_APERTURE_VIEW_LIMIT:
            break
    stats['proposed_directions'] = len(directions)
    stats['proposal_ns'] = time.perf_counter_ns() - started
    check_budget('focus_after_channel_throat_proposal')
    if not directions:
        stats['state'] = ('no_shared_projection' if any(path['state'] == 'no_shared_projection' for path in stats['paths'])
                          else 'no_supported_sections')
        return {}
    started = time.perf_counter_ns()
    try:
        cameras = _observation_target_cameras(prepared.region_mesh.vertices.tolist(), bounds,
                                              directions=directions)['views']
    except BlenderHostError:
        stats['state'] = 'camera_unavailable'
        votes = {}
    else:
        votes = probe(cameras)
        poses.extend(cameras)
        stats['state'] = 'sampled' if len(votes) == len(cameras) else 'probe_incomplete'
    stats['probe_ns'] = time.perf_counter_ns() - started
    stats['probe_views'] = len(votes)
    stats['probe_samples'] = len(votes) * _SPARSE_GRID_SIZE ** 2
    return votes


class _SideChannelLimit(Exception):
    """An incomplete side-channel search cannot contribute a candidate ray."""


class _LocalizedScanlineLimit(_SideChannelLimit):
    """The cumulative projected-pixel scanline allowance was exhausted."""


def _side_channel_clip(polygon, distances):
    result = clip_halfspace(polygon, distances)
    result = tuple(point for i, point in enumerate(result) if point != result[i - 1])
    if len(result) > _FOCUS_SIDE_CHANNEL_VERTEX_LIMIT:
        raise _SideChannelLimit('vertex_limit')
    _side_channel_check_coordinates(result)
    return result


def _side_channel_check_coordinates(points):
    if any(max(q.numerator.bit_length(), q.denominator.bit_length()) > _FOCUS_SIDE_CHANNEL_COORDINATE_BITS
           for point in points for q in point):
        raise _SideChannelLimit('coordinate_limit')


def _side_channel_sides(polygon):
    return zip(polygon, polygon[1:] + polygon[:1], strict=True)


def _side_channel_turn(a, b, p):
    return (b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0])


def _side_channel_kernel_empty(boundaries, check_budget):
    """Reject an inset-only miss by testing outward-relaxed original half-planes."""
    sections = [tuple(tuple(Fraction(float(value)) for value in point) for point in rim) for rim in boundaries]
    margin = _FOCUS_SIDE_CHANNEL_CLEARANCE
    bounds = [(min(c), max(c)) for c in zip(*sections[0], strict=True)]
    low, high = zip(*bounds, strict=True)
    window = ((low[0] - margin, low[1] - margin), (high[0] + margin, low[1] - margin),
              (high[0] + margin, high[1] + margin), (low[0] - margin, high[1] + margin))
    for outline in sections:
        check_budget('focus_side_channel_kernel_check')
        _side_channel_check_coordinates(outline)
        for a, b in _side_channel_sides(outline):
            padding = margin * max(abs(b[0] - a[0]), abs(b[1] - a[1]))
            window = _side_channel_clip(window, tuple(_side_channel_turn(a, b, p) + padding for p in window))
            if not window:
                return True
    return False


def _side_channel_projection(ray, dual):
    height = dot(ray, dual[2])
    if height <= 0:
        raise ArithmeticError('nonpositive_channel_height')
    point = dot(ray, dual[0]) / height, dot(ray, dual[1]) / height
    _side_channel_check_coordinates((point,))
    return point


def _side_channel_subtract(cell, wall):
    shared = cell
    for a, b in _side_channel_sides(wall):
        shared = _side_channel_clip(shared, tuple(_side_channel_turn(a, b, p) for p in shared))
        if signed_area(shared) <= 0:
            return [cell]
    if signed_area(shared) == signed_area(cell):
        return []
    pieces = []
    remaining = cell
    for a, b in _side_channel_sides(wall):
        distances = tuple(_side_channel_turn(a, b, p) for p in remaining)
        outside = _side_channel_clip(remaining, tuple(-d for d in distances))
        if signed_area(outside) > 0:
            pieces.append(outside)
        remaining = _side_channel_clip(remaining, distances)
    return pieces


def _side_channel_clearance2(point, a, b):
    return _side_channel_turn(a, b, point) ** 2 / ((b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2)


def _side_channel_blocked(point, wall, edge_on):
    threshold = _FOCUS_SIDE_CHANNEL_CLEARANCE
    if edge_on:
        # A nearly coincident ray cannot use a projected edge as clearance.
        return all(min(axis) - threshold <= x <= max(axis) + threshold
                   for x, axis in zip(point, zip(*wall, strict=True), strict=True))
    return not any(_side_channel_turn(a, b, point) < 0 and _side_channel_clearance2(point, a, b) > threshold ** 2
                   for a, b in _side_channel_sides(wall))


def _side_channel_count(path, stats, name, amount=1):
    path[name] += amount
    stats[name] += amount


def _side_channel_box(polygon, path, stats):
    if stats['box_vertices_scanned'] + len(polygon) > _FOCUS_SIDE_CHANNEL_BOX_VERTEX_LIMIT:
        raise _SideChannelLimit('box_vertex_limit')
    _side_channel_count(path, stats, 'box_vertices_scanned', len(polygon))
    left, bottom = polygon[0]
    right, top = left, bottom
    for x, y in polygon[1:]:
        left, right = min(left, x), max(right, x)
        bottom, top = min(bottom, y), max(top, y)
    return (left, right), (bottom, top)


def _side_channel_disjoint_boxes(a, b, path, stats, check_budget):
    if stats['box_checks'] % 16 == 0:
        check_budget('focus_side_channel_box_checks')
    if stats['box_checks'] >= _FOCUS_SIDE_CHANNEL_BOX_CHECK_LIMIT:
        raise _SideChannelLimit('box_check_limit')
    _side_channel_count(path, stats, 'box_checks')
    for (lo, hi), (other_lo, other_hi) in zip(a, b, strict=True):
        _side_channel_count(path, stats, 'box_axis_checks')
        # Exact closed boxes. Touching must continue to the original clip.
        if hi < other_lo or other_hi < lo:
            _side_channel_count(path, stats, 'box_skips')
            return True
    return False


def _side_channel_frame(source):
    """Use the actual near rim, independent of wall and patch discovery order."""
    axis = source.near.normal
    if np.dot(axis, source.axis) < 0:
        axis = -axis
    edge = source.near.points[1] - source.near.points[0]
    tangent = edge - np.dot(edge, axis) * axis
    tangent /= np.linalg.norm(tangent)
    return axis, np.column_stack((tangent, np.cross(axis, tangent)))


def _side_channel_blocks(mesh, source, target, frame, path, stats, check_budget):
    if not _side_channel_kernel_empty(source.projected_sections, check_budget):
        path['state'] = 'kernel_empty_unproved'
        return [], (), ()
    path['kernel_state'] = 'empty_proved'
    if stats['wall_rows_admitted'] + len(source.rows) > _FOCUS_SIDE_CHANNEL_WALL_LIMIT:
        raise _SideChannelLimit('wall_limit')
    stats['wall_rows_admitted'] += len(source.rows)
    faces = mesh.faces[source.rows].tolist()
    counts = {}
    for face in faces:
        for a, b in _side_channel_sides(face):
            key = tuple(sorted((a, b)))
            counts[key] = counts.get(key, 0) + 1
    rim_edges = {tuple(sorted((a, b))) for rim in (source.near, source.far)
                 for a, b in _side_channel_sides(rim.indices)}
    if (len(rim_edges) != len(source.near.indices) + len(source.far.indices)
            or any(count not in (1, 2) for count in counts.values())
            or {edge for edge, count in counts.items() if count == 1} != rim_edges):
        path['state'] = 'unsupported_wall_boundary'
        return [], (), ()

    axis, basis = frame
    u, v = map(vector, basis.T.tolist())
    n = vector(axis.tolist())
    dual = cross(v, n), cross(n, u), cross(u, v)
    origin = vector(target.tolist())
    angular, ordered = {}, []
    for row, face in zip(source.rows, faces, strict=True):
        check_budget('focus_side_channel_wall_projection')
        for index in face:
            if index not in angular:
                angular[index] = _side_channel_projection(subtract(vector(mesh.vertices[index].tolist()), origin), dual)
        wall = tuple(angular[i] for i in face)
        area = signed_area(wall)
        if area < 0:
            wall = wall[::-1]
        first = wall.index(min(wall))
        ordered.append((row, wall[first:] + wall[:first], area == 0))
        path['projected_wall_triangles'] += 1
        path['edge_on_triangles'] += area == 0
        stats['projected_wall_triangles'] += 1
    near = tuple(angular[i] for i in source.near.indices)
    far = tuple(angular[i] for i in source.far.indices)
    near = near if signed_area(near) > 0 else near[::-1]
    far = far if signed_area(far) > 0 else far[::-1]
    # Both old certified rims are convex within numeric tolerance. Start with a
    # true bounding rectangle and use only their actual oriented boundaries.
    x, y = zip(*near, strict=True)
    block = ((min(x), min(y)), (max(x), min(y)), (max(x), max(y)), (min(x), max(y)))
    for boundary in (near, far):
        for a, b in _side_channel_sides(boundary):
            block = _side_channel_clip(block, tuple(_side_channel_turn(a, b, p) for p in block))
    check_budget('focus_before_side_channel_wall_order')
    _side_channel_count(path, stats, 'wall_sort_rows', len(ordered))
    # Geometry determines the order. Equal keys have the same angular
    # footprint and only retain their respective current source numbers.
    ordered.sort(key=lambda row: tuple(sorted(row[1])))
    path['wall_processing_source_triangle_indices'] = [row for row, _, _ in ordered]
    check_budget('focus_after_side_channel_wall_order')
    blocks = [(block, _side_channel_box(block, path, stats))] if signed_area(block) > 0 else []
    path['peak_blocks'] = len(blocks)
    for _, wall, edge_on in ordered:
        check_budget('focus_side_channel_wall_subtraction')
        if not blocks:
            break
        if edge_on:
            continue
        _side_channel_count(path, stats, 'wall_rows_swept')
        wall_box = _side_channel_box(wall, path, stats)
        remaining = []
        for cell, cell_box in blocks:
            if _side_channel_disjoint_boxes(cell_box, wall_box, path, stats, check_budget):
                remaining.append((cell, cell_box))
            else:
                if stats['cell_triangle_checks'] % 16 == 0:
                    check_budget('focus_side_channel_split_cells')
                if stats['cell_triangle_checks'] >= _FOCUS_SIDE_CHANNEL_CELL_CHECK_LIMIT:
                    raise _SideChannelLimit('cell_check_limit')
                _side_channel_count(path, stats, 'cell_triangle_checks')
                for piece in _side_channel_subtract(cell, wall):
                    box = cell_box if piece is cell else _side_channel_box(piece, path, stats)
                    remaining.append((piece, box))
            path['peak_blocks'] = max(path['peak_blocks'], len(remaining))
            if len(remaining) > _FOCUS_SIDE_CHANNEL_FRAGMENT_LIMIT:
                raise _SideChannelLimit('fragment_limit')
        blocks = remaining
    path['final_blocks'] = len(blocks)
    path['state'] = 'open_blocks' if blocks else 'no_open_block'
    return [cell for cell, _ in blocks], [(wall, edge_on) for _, wall, edge_on in ordered], dual


def _side_channel_rays(blocks, walls, dual, source, target, frame, check_budget):
    margin2 = _FOCUS_SIDE_CHANNEL_CLEARANCE ** 2
    ranked = []
    for ordinal, cell in enumerate(blocks):
        check_budget('focus_side_channel_rank_block')
        centre = tuple(sum(values) / len(cell) for values in zip(*cell, strict=True))
        clearance = min(_side_channel_clearance2(centre, a, b) for a, b in _side_channel_sides(cell))
        if clearance > margin2:
            ranked.append((clearance, ordinal, centre))
    candidates = []
    axis, basis = frame
    for _, ordinal, centre in sorted(ranked, key=lambda row: -row[0]):
        check_budget('focus_side_channel_validate_direction')
        cell = blocks[ordinal]
        ray = axis + basis @ np.asarray(centre, dtype=float)
        ray /= np.linalg.norm(ray)
        rounded = _side_channel_projection(vector(ray.tolist()), dual)
        if any(_side_channel_turn(a, b, rounded) <= 0 for a, b in _side_channel_sides(cell)):
            continue
        clearance = min(_side_channel_clearance2(rounded, a, b) for a, b in _side_channel_sides(cell))
        if clearance <= margin2 or any(_side_channel_blocked(rounded, wall, edge_on) for wall, edge_on in walls):
            continue
        ends = [(target + ray * (np.dot(rim.points[0] - target, rim.normal) / np.dot(ray, rim.normal))).tolist()
                for rim in (source.near, source.far)]
        sections = [(target + ray * (level / np.dot(ray, source.axis))).tolist() for level in source.levels_world]
        candidates.append((clearance, ray, dict(block_index=ordinal, angular_block_area=float(signed_area(cell)),
                          angular_clearance=math.sqrt(float(clearance)), near_point_world_m=ends[0],
                          far_point_world_m=ends[1], section_points_world_m=sections)))
        if len(candidates) >= _FOCUS_SIDE_CHANNEL_RAY_LIMIT:
            break
    return candidates


def _probe_side_channel(prepared, normal, poses, bounds, side_inputs, throat_paths, remaining, probe, check_budget):
    check_budget('focus_before_side_channel_proposal')
    started = time.perf_counter_ns()
    stats = dict(method='exact_projected_wall_subtraction', state='no_open_block',
                 wall_order_rule='canonical_exact_angular_triangle',
                 minimum_angular_clearance=float(_FOCUS_SIDE_CHANNEL_CLEARANCE),
                 paths=[], candidates={}, wall_rows_admitted=0, projected_wall_triangles=0, cell_triangle_checks=0,
                 wall_sort_rows=0, wall_rows_swept=0, box_checks=0, box_axis_checks=0, box_skips=0, box_vertices_scanned=0,
                 proposed_directions=0, probe_views=0, probe_samples=0, proposal_ns=0, probe_ns=0)
    vertices = prepared.region_mesh.vertices
    target = (vertices / len(vertices)).sum(axis=0)
    proposals = []
    for source in side_inputs:
        index = throat_paths[source.channel_path_index]['object_index']
        path = dict(channel_path_index=source.channel_path_index, object_index=index,
                    state='unsupported_projection', kernel_state='unproved', wall_source_triangle_indices=source.rows,
                    wall_processing_source_triangle_indices=[], wall_sort_rows=0, wall_rows_swept=0,
                    box_checks=0, box_axis_checks=0, box_skips=0, box_vertices_scanned=0,
                    projected_wall_triangles=0, edge_on_triangles=0, peak_blocks=0, final_blocks=0, cell_triangle_checks=0)
        stats['paths'].append(path)
        try:
            with np.errstate(over='raise', invalid='raise', divide='raise'):
                frame = _side_channel_frame(source)
                blocks, walls, dual = _side_channel_blocks(prepared.meshes[index], source, target, frame, path, stats,
                                                          check_budget)
                rows = _side_channel_rays(blocks, walls, dual, source, target, frame, check_budget)
        except _SideChannelLimit as error:
            stats['state'] = path['state'] = str(error)
            stats['proposal_ns'] = time.perf_counter_ns() - started
            return {}, stats
        except (FloatingPointError, ArithmeticError):
            path['state'] = 'unsupported_projection'
            continue
        path_index = len(stats['paths']) - 1
        proposals.extend((clearance, ray, dict(data, path_index=path_index, object_index=index))
                         for clearance, ray, data in rows)
    existing = [np.asarray(pose['target_to_eye_unit']) for pose in poses]
    directions = []
    for _, ray, data in sorted(proposals, key=lambda row: -row[0]):
        if np.dot(ray, normal) <= 1e-8 or any(np.linalg.norm(ray - eye) <= 1e-12 for eye in existing):
            continue
        name = f'SIDE_CHANNEL_{len(directions)}'
        directions.append((name, ray.tolist()))
        existing.append(ray)
        stats['candidates'][name] = data
        if len(directions) >= remaining:
            break
    stats['proposed_directions'] = len(directions)
    stats['proposal_ns'] = time.perf_counter_ns() - started
    check_budget('focus_after_side_channel_proposal')
    if not directions:
        if any(path['state'] != 'no_open_block' for path in stats['paths']):
            stats['state'] = 'no_supported_direction'
        return {}, stats
    started = time.perf_counter_ns()
    try:
        cameras = _observation_target_cameras(vertices.tolist(), bounds, directions=directions)['views']
    except BlenderHostError:
        stats['state'] = 'camera_unavailable'
        votes = {}
    else:
        votes = probe(cameras)
        poses.extend(cameras)
        stats['state'] = 'sampled' if len(votes) == len(cameras) else 'probe_incomplete'
    stats['probe_ns'] = time.perf_counter_ns() - started
    stats['probe_views'] = len(votes)
    stats['probe_samples'] = len(votes) * _SPARSE_GRID_SIZE ** 2
    return votes, stats


@dataclass
class _RectangularWindow:
    basis: tuple
    dual: tuple
    target: tuple
    target_depth: Fraction
    depths: tuple
    slopes: tuple
    limits: tuple = ()
    source_local: tuple = ()


def _rectangular_wall_strip(faces, layers, path, stats, check_budget):
    """Check the actual oriented pair of triangles on every adjacent slab side."""
    if len(faces) != 8 * (len(layers) - 1):
        return False
    expected = {}
    for slab, (near, far) in enumerate(zip(layers, layers[1:])):
        for side in range(4):
            following = (side + 1) % 4
            a, b, c, d = near[side], near[following], far[following], far[side]
            for diagonal, pair in enumerate((((a, b, c), (a, c, d)), ((a, b, d), (b, c, d)))):
                for face in pair:
                    expected[tuple(sorted(face))] = (slab, side, diagonal, canonical_triangle(face))
    fills = {}
    forward = None
    for offset, row in enumerate(faces):
        if offset % 32 == 0:
            check_budget('focus_rectangular_channel_wall_faces')
        path['wall_faces_checked'] += 1
        stats['wall_faces_checked'] += 1
        key = tuple(sorted(row))
        entry = expected.pop(key, None)
        if entry is None:
            return False
        slab, side, diagonal, winding = entry
        same_direction = canonical_triangle(tuple(row)) == winding
        if forward is None:
            forward = same_direction
        if forward != same_direction:
            return False
        found = fills.setdefault((slab, side), [])
        found.append(diagonal)
    return len(fills) == 4 * (len(layers) - 1) and all(
        len(rows) == 2 and rows[0] == rows[1] for rows in fills.values())


def _partial_rectangular_source(depths, limits, target, target_local, path, stats, check_budget):
    """Find a common strict source point after eliminating the two slope variables."""
    check_budget('focus_before_partial_source_proposal')
    trace = dict(state='no_positive_source_support', constraints_checked=0, polygon_vertex_visits=0,
                 polygon_vertices_peak=3)
    path['partial_source'] = trace
    aggregate = stats.setdefault('partial_source', dict(constraints_checked=0, polygon_vertex_visits=0))
    zero, one = Fraction(0), Fraction(1)
    support = ((zero, zero), (one, zero), (zero, one))
    layers = tuple(zip(depths, limits, strict=True))
    for axis in range(2):
        for i, (near_depth, near_bounds) in enumerate(layers):
            lo = near_bounds[2 * axis]
            for j, (far_depth, far_bounds) in enumerate(layers):
                if i == j:
                    continue
                if aggregate['constraints_checked'] % 32 == 0:
                    check_budget('focus_partial_source_constraints')
                if aggregate['constraints_checked'] >= _FOCUS_RECTANGULAR_PARTIAL_CONSTRAINT_LIMIT:
                    trace['state'] = 'constraint_limit'
                    return None
                aggregate['constraints_checked'] += 1
                trace['constraints_checked'] += 1
                hi = far_bounds[2 * axis + 1]
                # All ray denominators are positive. Multiplying lower_i <=
                # upper_j cancels the source coordinate/depth product, so
                # this slack is affine on the SAME target triangle for u and v.
                corners = [(hi - p[axis]) * (near_depth - p[2]) - (lo - p[axis]) * (far_depth - p[2])
                           for p in target_local]
                largest = max(corners)
                if largest <= 0:
                    trace['state'] = ('no_strict_slope' if all(c == 0 for c in corners)
                                      else 'zero_area_contact' if largest == 0 else 'no_positive_source_support')
                    return None
                if min(corners) >= 0:
                    continue
                if aggregate['polygon_vertex_visits'] + len(support) > _FOCUS_RECTANGULAR_PARTIAL_VERTEX_VISIT_LIMIT:
                    trace['state'] = 'polygon_visit_limit'
                    return None
                trace['polygon_vertex_visits'] += len(support)
                aggregate['polygon_vertex_visits'] += len(support)
                a, b, c = corners
                slacks = tuple(a + (b - a) * x + (c - a) * y for x, y in support)
                support = tuple(dict.fromkeys(clip_halfspace(support, slacks)))
                trace['polygon_vertices_peak'] = max(trace['polygon_vertices_peak'], len(support))
                if len(support) > _FOCUS_RECTANGULAR_PARTIAL_VERTEX_LIMIT:
                    trace['state'] = 'polygon_limit'
                    return None
                area = signed_area(support)
                if area <= 0:
                    if support:
                        trace['state'] = 'zero_area_contact'
                    return None
                try:
                    _side_channel_check_coordinates(support)
                except _SideChannelLimit:
                    trace['state'] = 'coordinate_limit'
                    return None

    x, y = (sum(values) / len(support) for values in zip(*support, strict=True))
    weights = (one - x - y, x, y)
    local = tuple(dot(weights, column) for column in zip(*target_local, strict=True))
    world = tuple(dot(weights, column) for column in zip(*target, strict=True))
    slopes = []
    for axis in range(2):
        intervals = [((bounds[2 * axis] - local[axis]) / (depth - local[2]),
                      (bounds[2 * axis + 1] - local[axis]) / (depth - local[2])) for depth, bounds in layers]
        slopes.append((max(lo for lo, _ in intervals), min(hi for _, hi in intervals)))
    if min(weights) <= 0 or any(lo >= hi for lo, hi in slopes):
        trace['state'] = 'no_strict_slope'
        return None
    check_budget('focus_after_partial_source_proposal')
    trace.update(state='positive_area_support', feasible_source_area_fraction_exact=str(2 * signed_area(support)),
                 source_support_barycentric_exact=[[str(one - x - y), str(x), str(y)] for x, y in support],
                 anchor_barycentric_exact=list(map(str, weights)), anchor_world_m_exact=list(map(str, world)))
    return world, local[2], tuple(slopes)


def _rectangular_channel_window(mesh, first, second, rows, target_vertices, path, stats, check_budget):
    """Certify original rectangular rings and intersect all whole-target slope constraints."""
    check_budget('focus_before_rectangular_channel_proposal')
    if target_vertices.shape != (3, 3) or len(first.indices) != 4 or len(second.indices) != 4:
        return None
    if stats['wall_faces_admitted'] + len(rows) > _FOCUS_RECTANGULAR_CHANNEL_FACE_LIMIT:
        path['state'] = 'wall_face_limit'
        return None
    stats['wall_faces_admitted'] += len(rows)
    walls = mesh.faces[rows]
    used = np.unique(walls)
    if len(used) > 4 * _FOCUS_RECTANGULAR_CHANNEL_LAYER_LIMIT:
        path['state'] = 'layer_limit'
        return None
    points = {i: vector(mesh.vertices[i].tolist()) for i in used.tolist()}
    target = tuple(vector(row) for row in target_vertices.tolist())
    _side_channel_check_coordinates((*points.values(), *target))
    if not any(cross(subtract(target[1], target[0]), subtract(target[2], target[0]))):
        path['state'] = 'unsupported_target'
        return None
    origin = points[first.indices[0]]
    u = subtract(points[first.indices[1]], origin)
    v = subtract(points[first.indices[-1]], origin)
    if not any(u) or not any(v) or dot(u, v):
        return None
    axis = cross(u, v)
    if dot(axis, subtract(points[second.indices[0]], origin)) < 0:
        axis = tuple(-q for q in axis)
    basis = (u, v, axis)
    dual = tuple(tuple(k / dot(direction, direction) for k in direction) for direction in basis)

    def local(point):
        delta = subtract(point, origin)
        return tuple(dot(delta, direction) for direction in dual)

    stations = {}
    for i, point in points.items():
        x, y, z = local(point)
        stations.setdefault(z, []).append((x, y, i))
    ordered = sorted(stations.items())
    if len(ordered) > _FOCUS_RECTANGULAR_CHANNEL_LAYER_LIMIT:
        path['state'] = 'layer_limit'
        return None
    depths, corners, limits = [], [], []
    for depth, ring in ordered:
        check_budget('focus_rectangular_channel_layers')
        path['layers_checked'] += 1
        stats['layers_checked'] += 1
        if len(ring) != 4:
            return None
        by_point = {(x, y): i for x, y, i in ring}
        x0, x1 = min(x for x, _, _ in ring), max(x for x, _, _ in ring)
        y0, y1 = min(y for _, y, _ in ring), max(y for _, y, _ in ring)
        outline = ((x0, y0), (x1, y0), (x1, y1), (x0, y1))
        if x0 >= x1 or y0 >= y1 or set(by_point) != set(outline):
            return None
        depths.append(depth)
        corners.append([by_point[p] for p in outline])
        limits.append((x0, x1, y0, y1))
    if (not corners or set(corners[0]) != set(first.indices)
            or set(corners[-1]) != set(second.indices)):
        return None
    wall_slopes = [tuple((b - a) / (z1 - z0) for a, b in zip(lo, hi, strict=True))
                   for z0, z1, lo, hi in zip(depths[:-1], depths[1:], limits[:-1], limits[1:], strict=True)]
    true_stations = sum(a != b for a, b in zip(wall_slopes, wall_slopes[1:]))
    if true_stations <= _FOCUS_CHANNEL_SECTION_LIMIT:
        return None
    if not _rectangular_wall_strip(walls.tolist(), corners, path, stats, check_budget):
        path['state'] = 'unsupported_wall_strip'
        return None
    target_local = [local(p) for p in target]
    if max(p[2] for p in target_local) >= depths[0]:
        path['state'] = 'unsupported_target'
        return None
    path.update(origin_world_m=[float(q) for q in origin],
                basis_world_exact=[[str(q) for q in direction] for direction in basis],
                true_internal_stations=true_stations,
                stations=[dict(source_vertex_indices=ids, depth_exact=str(z),
                               uv_bounds_exact=[str(q) for q in limit])
                          for z, ids, limit in zip(depths, corners, limits, strict=True)])
    slopes = [(None, None), (None, None)]
    for depth, limit in zip(depths, limits, strict=True):
        check_budget('focus_rectangular_channel_constraints')
        for x, y, z in target_local:
            path['target_layer_pairs_checked'] += 1
            stats['target_layer_pairs_checked'] += 1
            for j, value in enumerate((x, y)):
                interval = ((limit[2 * j] - value) / (depth - z), (limit[2 * j + 1] - value) / (depth - z))
                lo, hi = slopes[j]
                slopes[j] = interval if lo is None else (max(lo, interval[0]), min(hi, interval[1]))
    path['whole_target_slope_bounds_exact'] = [[str(lo), str(hi)] for lo, hi in slopes]
    # Each vertex trajectory is affine within a wall slab. Positive margins
    # at every station also cover the whole target triangle between stations.
    if any(lo >= hi for lo, hi in slopes):
        path['state'] = 'no_common_slope'
        partial = _partial_rectangular_source(depths, limits, target, target_local, path, stats, check_budget)
        if partial is None:
            return None
        anchor, depth, slopes = partial
        path['state'] = 'partial_slope_window'
        return _RectangularWindow(basis, dual, anchor, depth, tuple(depths), slopes, tuple(limits), tuple(target_local))
    centroid = tuple(sum(axis) / 3 for axis in zip(*target, strict=True))
    path['state'] = 'slope_window'
    return _RectangularWindow(basis, dual, centroid, local(centroid)[2], tuple(depths), tuple(slopes))


def _rectangular_camera_evidence(window, direction):
    ray = vector(direction)
    slopes = tuple(dot(ray, dual) for dual in window.dual)
    if slopes[2] <= 0:
        return None
    u, v = (q / slopes[2] for q in slopes[:2])
    if any(not lo < actual < hi for actual, (lo, hi) in zip((u, v), window.slopes, strict=True)):
        return None
    points = [[float(q + (depth - window.target_depth) / slopes[2] * component)
               for q, component in zip(window.target, ray, strict=True)] for depth in window.depths]
    return dict(checked_camera_slopes_exact=[str(u), str(v)],
                near_point_world_m=points[0], far_point_world_m=points[-1], section_points_world_m=points[1:-1])


def _localized_patch_polygon(window, pose, vertices, slopes, check_budget):
    """Project only the source subset exposed by this actual candidate direction."""
    patch = ((Fraction(0), Fraction(0)), (Fraction(1), Fraction(0)), (Fraction(0), Fraction(1)))
    for depth, limits in zip(window.depths, window.limits, strict=True):
        check_budget('focus_localized_probe_support')
        for axis, slope in enumerate(slopes):
            at_layer = [p[axis] + (depth - p[2]) * slope for p in window.source_local]
            for bound, side in ((limits[2 * axis], 1), (limits[2 * axis + 1], -1)):
                a, b, c = (side * (q - bound) for q in at_layer)
                if min(a, b, c) >= 0:
                    continue
                patch = tuple(dict.fromkeys(clip_halfspace(patch, tuple(
                    a + (b - a) * x + (c - a) * y for x, y in patch))))
                if len(patch) > _FOCUS_RECTANGULAR_PARTIAL_VERTEX_LIMIT or signed_area(patch) <= 0:
                    return ()
                _side_channel_check_coordinates(patch)
    view, projection = (tuple(tuple(map(Fraction, row)) for row in pose[name][:3])
                        for name in ('view_matrix', 'projection_matrix'))
    size = pose['size_px'][0]
    corners = []
    for vertex in vertices.tolist():
        p = vector(vertex)
        camera = tuple(dot(p, row[:3]) + row[3] for row in view)
        x, y = (dot(camera, row[:3]) + row[3] for row in projection[:2])
        corners.append(((x + 1) * (size - 1) / 2, (1 - y) * (size - 1) / 2))
    polygon = tuple(tuple(a + (b - a) * x + (c - a) * y for a, b, c in zip(*corners, strict=True))
                    for x, y in patch)
    _side_channel_check_coordinates(polygon)
    return polygon if signed_area(polygon) else ()


def _localized_pixel_rows(polygon, size):
    if not polygon:
        return range(0)
    ymin, ymax = min(p[1] for p in polygon), max(p[1] for p in polygon)
    first, last = max(0, math.floor(ymin - Fraction(1, 2)) + 1), min(size - 1, math.ceil(ymax - Fraction(1, 2)) - 1)
    return range(first, last + 1)


def _localized_anchor_rows(rows, anchor_y):
    if not rows:
        return
    first = max(rows.start, min(rows.stop - 1, math.ceil(anchor_y) - 1))
    yield first
    lower, upper = first - 1, first + 1
    while lower >= rows.start or upper < rows.stop:
        if lower >= rows.start and (upper >= rows.stop or 2 * anchor_y <= lower + upper + 1):
            yield lower
            lower -= 1
        else:
            yield upper
            upper += 1


def _localized_pixel_spans(polygon, size, stats, check_budget, *, foreground=False, bounded=None):
    """Find eligible integer-centre spans without materializing any image-sized grid."""
    if not polygon:
        return []
    rows = _localized_pixel_rows(polygon, size)
    if bounded is not None:
        check_budget('focus_before_bounded_scanline_prepare')
        anchor_y = sum(p[1] for p in polygon) / len(polygon)
        bounded.update(anchor_y_px_exact=str(anchor_y), first_row=rows.start, last_row=rows.stop - 1,
                       checked_rows=[], scanlines_before=stats['scanlines_checked'],
                       scanline_limit=_FOCUS_LOCALIZED_SCANLINE_LIMIT)
        rows = _localized_anchor_rows(rows, anchor_y)
        centres = 0
        state = 'rows_complete'
    grid = tuple((2 * i + 1) * size // (2 * _SPARSE_GRID_SIZE) for i in range(_SPARSE_GRID_SIZE))
    spans = []
    limit = _FOCUS_FOREGROUND_SCANLINE_LIMIT if foreground else _FOCUS_LOCALIZED_SCANLINE_LIMIT
    checkpoint = 'focus_foreground_span_exclusion' if foreground else 'focus_localized_probe_scanlines'
    for row in rows:
        if stats['scanlines_checked'] % 16 == 0:
            check_budget(checkpoint)
        if stats['scanlines_checked'] >= limit:
            if bounded is not None:
                state = 'scanline_limit'
                break
            raise _LocalizedScanlineLimit('scanline_limit')
        stats['scanlines_checked'] += 1
        if bounded is not None:
            bounded['checked_rows'].append(row)
            old_length = len(spans)
        y = Fraction(2 * row + 1, 2)
        intersections = [x0 + (x1 - x0) * (y - y0) / (y1 - y0)
                         for (x0, y0), (x1, y1) in _side_channel_sides(polygon)
                         if y0 != y1 and min(y0, y1) <= y <= max(y0, y1)]
        if not intersections:
            continue
        left = max(0, math.floor(min(intersections) - Fraction(1, 2)) + 1)
        right = min(size - 1, math.ceil(max(intersections) - Fraction(1, 2)) - 1)
        if row in grid:
            for column in grid:
                if left <= column <= right:
                    if left < column:
                        spans.append((row, left, column - 1))
                    left = column + 1
        if left <= right:
            spans.append((row, left, right))
        if bounded is not None:
            centres += sum(hi - lo + 1 for _, lo, hi in spans[old_length:])
            if centres >= bounded['target_centres']:
                state = 'enough_centres'
                break
    if bounded is not None:
        check_budget('focus_after_bounded_scanline_prepare')
        bounded.update(state=state, scanlines_checked=stats['scanlines_checked'], eligible_pixel_centres=centres)
        spans.sort()
    return spans


def _localized_pixel_order(spans, count):
    """Visit widely separated parts of the patch first, with no repeated addresses."""
    ends = []
    for _, first, last in spans:
        ends.append((ends[-1] if ends else 0) + last - first + 1)
    pending = [(-ends[-1], 0, ends[-1])]
    positions = []
    while pending and len(positions) < count:
        _, low, high = heappop(pending)
        rank = (low + high) // 2
        i = bisect_right(ends, rank)
        row, left, right = spans[i]
        offset = rank - (ends[i - 1] if i else 0)
        # A cyclic row offset avoids anchoring every rank at the same column
        # when a rectangular strip spans many equal-width rows.
        positions.append((row, left + (offset + row) % (right - left + 1)))
        for a, b in ((low, rank), (rank + 1, high)):
            if a < b:
                heappush(pending, (a - b, a, b))
    return positions


def _localized_sample_batch(prepared, mask, camera, pixels, record, stats, check_budget):
    check_budget('focus_localized_probe_samples')
    stats['samples_checked'] += len(pixels)
    started = time.perf_counter_ns()
    try:
        winners = sample_attention_pixels(prepared.meshes, camera, object_mask=mask, pixels=pixels,
                                          check_budget=check_budget)
    except FloatingPointError:
        winners = None
    stats['sample_ns'] += time.perf_counter_ns() - started
    if winners is None:
        record['state'] = 'sampler_unavailable'
        record['samples'].extend(dict(row=row, column=col, status='unverified') for row, col in pixels)
        return
    source, = prepared.source_triangle_indices
    for (row, col), winner in zip(pixels, winners, strict=True):
        owner, face, depth = winner if winner is not None else (None, None, None)
        hit = owner == prepared.object_index and face == source
        record['hits'] += int(hit)
        record['samples'].append(dict(row=row, column=col, owner_object_index=owner,
                                      owner_source_triangle_index=face, depth_m=depth, target_hit=hit))


def _foreground_mesh_edges(mesh, check_budget):
    faces = [tuple(map(int, face)) for face in mesh.faces.tolist()]
    edges = {}
    for index, face in enumerate(faces):
        if index % 16 == 0:
            check_budget('focus_foreground_source_search')
        for a, b in _side_channel_sides(face):
            edges.setdefault(tuple(sorted((a, b))), []).append(index)
    return faces, edges, {}


def _foreground_plane_sources(mesh, seed, graph, added):
    """Extend a measured seed only across indexed two-face edges on its plane."""
    faces, edges, vertices = graph

    def points(row):
        for index in faces[row]:
            if index not in vertices:
                vertices[index] = vector(mesh.vertices[index].tolist())
        return tuple(vertices[index] for index in faces[row])

    a, b, c = points(seed)
    normal = cross(subtract(b, a), subtract(c, a))
    if not any(normal):
        return
    offset = dot(normal, a)
    queue = [(seed, (a, b, c))]
    for row, triangle in queue:
        for a, b in _side_channel_sides(faces[row]):
            neighbours = edges[tuple(sorted((a, b)))]
            if len(neighbours) != 2:
                continue
            for neighbour in neighbours:
                if neighbour in added:
                    continue
                adjacent = points(neighbour)
                if all(dot(normal, point) == offset for point in adjacent):
                    queue.append((neighbour, adjacent))
                    # The caller admits each row before requesting the next.
                    yield neighbour, row, adjacent


def _foreground_depth_triangle(triangle, view, projection, size):
    screen, depths, clip_z = [], [], []
    for point in triangle:
        camera = tuple(dot(point, row[:3]) + row[3] for row in view)
        x, y, z = (dot(camera, row[:3]) + row[3] for row in projection)
        screen.append(((x + 1) * (size - 1) / 2, (1 - y) * (size - 1) / 2))
        depths.append(-camera[2])
        clip_z.append(z)
    _side_channel_check_coordinates(tuple(screen) + (tuple(depths), tuple(clip_z)))
    area = _side_channel_turn(*screen)
    extent = max(abs(x) for point in screen for x in point)
    if abs(area) * (1 << 36) <= max(size, extent) ** 2:
        return None
    if area < 0:
        screen.reverse()
        depths.reverse()
        clip_z.reverse()
    return tuple(screen), tuple(depths), abs(area), tuple(clip_z)


def _foreground_depth_at(triangle, point, *, clip=False):
    (a, b, c), depths, area, clip_z = triangle
    z0, z1, z2 = clip_z if clip else depths
    return z0 + ((z1 - z0) * _side_channel_turn(a, point, c)
                 + (z2 - z0) * _side_channel_turn(a, b, point)) / area


def _foreground_exclude(spans, blocked, stats, check_budget):
    excluded = []
    changed = {}
    for row, lo, hi in blocked:
        check_budget('focus_foreground_span_exclusion')
        pending = changed.get(row, spans.get(row, ()))
        if stats['span_checks'] + len(pending) > _FOCUS_FOREGROUND_SPAN_CHECK_LIMIT:
            raise _SideChannelLimit('span_check_limit')
        stats['span_checks'] += len(pending)
        clipped = []
        for first, last in pending:
            left, right = max(first, lo), min(last, hi)
            if left > right:
                clipped.append((first, last))
                continue
            excluded.append((row, left, right))
            if first < left:
                clipped.append((first, left - 1))
            if right < last:
                clipped.append((right + 1, last))
        if pending:
            changed[row] = clipped
    spans.update(changed)
    return excluded


def _foreground_clip_depth(support, target, foreground, size, evidence):
    overlap = clip_convex(support, foreground[0])
    _side_channel_check_coordinates(overlap)
    if signed_area(overlap) <= 0:
        evidence['state'] = 'no_positive_overlap'
        return ()

    def gap(p):
        return _foreground_depth_at(target, p) - _foreground_depth_at(foreground, p)

    def depth(p):
        return _foreground_depth_at(foreground, p)

    def ndc(p):
        return _foreground_depth_at(foreground, p, clip=True)

    slope_scale = max(size ** 2 / target[2], size ** 2 / foreground[2], 1)
    margin = max(map(abs, target[1] + foreground[1])) * slope_scale / (1 << 36)
    clip_guard = _FOCUS_FOREGROUND_CLIP_GUARD
    gaps = tuple(map(gap, overlap))
    _side_channel_check_coordinates((gaps + (margin,),))
    evidence.update(overlap_xy_px_exact=[list(map(str, p)) for p in overlap],
                    min_depth_gap_m_exact=str(min(gaps)), max_depth_gap_m_exact=str(max(gaps)),
                    depth_guard_m_exact=str(margin), clip_guard_ndc_exact=str(clip_guard),
                    state='depth_or_clip_uncertain')
    if max(gaps) <= margin:
        return ()
    # Orthographic depth and clip z are affine on screen. Intersect the
    # overlap with each closed, inward-offset half-space. Their strict
    # positive guards retain a margin even at a newly cut vertex.
    front = overlap
    for field, bound, sign in ((gap, margin, 1), (depth, margin, 1),
                               (ndc, -1 + clip_guard, 1), (ndc, 1 - clip_guard, -1)):
        front = _side_channel_clip(front, tuple(sign * (field(p) - bound) for p in front))
        if signed_area(front) <= 0:
            return ()
    depths, clips = tuple(map(depth, front)), tuple(map(ndc, front))
    front_gaps = tuple(map(gap, front))
    evidence.update(excluded_xy_px_exact=[list(map(str, p)) for p in front],
                    excluded_min_depth_gap_m_exact=str(min(front_gaps)),
                    excluded_min_source_depth_m_exact=str(min(depths)),
                    excluded_clip_z_bounds_exact=[str(min(clips)), str(max(clips))])
    return front


@dataclass
class _ForegroundTrial:
    camera: dict
    support: tuple
    spans: list
    record: dict
    ordinary: list
    trace: dict = field(default_factory=lambda: dict(seed_samples=[], sources=[], adjacency={},
                                                   excluded_centres=0, surviving_centres=None))
    seeds: set = field(default_factory=set)
    rows: dict = field(default_factory=dict)
    adjacency: dict = field(default_factory=dict)
    projection: tuple | None = None
    almost_visible: bool = False
    stopped_geometry: bool = False


def _foreground_update(prepared, mask, trial, stats, batch, check_budget):
    check_budget('focus_before_foreground_feedback')
    size = trial.camera['size_px'][0]
    selected, = prepared.source_triangle_indices
    target = prepared.object_index
    if trial.projection is None:
        view, projection = (tuple(tuple(map(Fraction, row)) for row in trial.camera[key][:3])
                            for key in ('view_matrix', 'projection_matrix'))
        source = prepared.meshes[target]
        triangle = tuple(vector(p.tolist()) for p in source.vertices[source.faces[selected]])
        target_depth = _foreground_depth_triangle(triangle, view, projection, size)
        if target_depth is None or min(target_depth[1]) <= 0 or any(not -1 < z < 1 for z in target_depth[3]):
            raise _SideChannelLimit('target_projection_uncertain')
        support = trial.support if signed_area(trial.support) > 0 else trial.support[::-1]
        trial.projection = view, projection, target_depth, clip_convex(support, target_depth[0])
    view, projection, target_depth, support = trial.projection
    by_row = {}
    for row, first, last in trial.spans:
        by_row.setdefault(row, []).append((first, last))

    def admit(owner, face, seed, via, points):
        check_budget('focus_foreground_depth_proof')
        if stats['proofs_checked'] >= _FOCUS_FOREGROUND_PROOF_LIMIT:
            raise _SideChannelLimit('proof_limit')
        stats['proofs_checked'] += 1
        trial.rows[owner].add(face)
        evidence = dict(object_index=owner, source_triangle_index=face, seed_source_triangle_index=seed,
                        via_source_triangle_index=via, batch_index=batch, state='projection_uncertain')
        trial.trace['sources'].append(evidence)
        try:
            foreground = _foreground_depth_triangle(points, view, projection, size)
            if foreground is None:
                return
            front = _foreground_clip_depth(support, target_depth, foreground, size, evidence)
            if not front:
                return
            blocked = _localized_pixel_spans(front, size, stats, check_budget, foreground=True)
            removed = _foreground_exclude(by_row, blocked, stats, check_budget)
        except _SideChannelLimit as error:
            evidence['state'] = str(error)
            if str(error) in ('span_check_limit', 'scanline_limit'):
                raise
            return
        stats['certified_faces'] += 1
        trial.trace['excluded_centres'] += sum(last - first + 1 for _, first, last in removed)
        evidence.update(state='strictly_foreground', excluded_spans=removed)

    try:
        for i, sample in enumerate(trial.record['samples']):
            owner, face = sample.get('owner_object_index'), sample.get('owner_source_triangle_index')
            depth = sample.get('depth_m')
            if (owner is None or not 0 <= owner < len(mask) or not mask[owner] or face is None
                    or not 0 <= face < len(prepared.meshes[owner].faces) or (owner, face) == (target, selected)
                    or not (depth > 0 and math.isfinite(depth)) or (owner, face) in trial.seeds):
                continue
            trial.seeds.add((owner, face))
            trial.trace['seed_samples'].append(dict(sample_index=i, row=sample['row'], column=sample['column'],
                object_index=owner, source_triangle_index=face, depth_m=depth, batch_index=batch))
            known = trial.rows.setdefault(owner, {selected} if owner == target else set())
            mesh = prepared.meshes[owner]
            if face in known:
                continue
            admit(owner, face, face, None, tuple(vector(p.tolist()) for p in mesh.vertices[mesh.faces[face]]))
            if owner not in trial.adjacency:
                check_budget('focus_foreground_source_search')
                reason = 'searched'
                if len([graph for graph in trial.adjacency.values() if graph is not None]) >= _FOCUS_FOREGROUND_OWNER_LIMIT:
                    reason = 'owner_limit'
                elif stats['faces_checked'] + len(mesh.faces) > _FOCUS_FOREGROUND_FACE_LIMIT:
                    reason = 'face_limit'
                trial.trace['adjacency'][owner] = dict(state=reason, mesh_face_count=len(mesh.faces))
                trial.adjacency[owner] = None
                if reason == 'searched':
                    stats['faces_checked'] += len(mesh.faces)
                    trial.adjacency[owner] = _foreground_mesh_edges(mesh, check_budget)
            graph = trial.adjacency[owner]
            if graph is not None:
                for row, via, points in _foreground_plane_sources(mesh, face, graph, known):
                    admit(owner, row, face, via, points)
    finally:
        trial.spans = [(row, first, last) for row, intervals in by_row.items() for first, last in intervals]


def _foreground_remaining_spans(spans, samples):
    tested = {}
    for sample in samples:
        tested.setdefault(sample['row'], []).append(sample['column'])
    for values in tested.values():
        values.sort()
    remaining = []
    for row, first, last in spans:
        for point in tested.get(row, ()):
            if first <= point <= last:
                if first < point:
                    remaining.append((row, first, point - 1))
                first = point + 1
        if first <= last:
            remaining.append((row, first, last))
    return remaining


def _foreground_trial_size(trial):
    return sum(last - first + 1 for _, first, last in trial.spans)


def _foreground_probe_batch(prepared, mask, trial, localized, stats, *, scout, reserved, check_budget):
    record = trial.record
    allowance = _FOCUS_LOCALIZED_SAMPLE_LIMIT - localized['samples_checked'] - reserved
    available = _foreground_trial_size(trial)
    if record['state'] == 'sampler_unavailable' or min(allowance, available) + record['hits'] < _MIN_SURFACE_PIXELS:
        return False
    count = min(_FOCUS_ITERATIVE_BATCH_SIZE, allowance, available)
    use_mask = trial.trace['excluded_centres'] > 0
    phase = 'feedback' if use_mask else 'scout' if scout else 'ordinary_remainder'
    if use_mask:
        pixels = _localized_pixel_order(trial.spans, count)
    else:
        tested = {(sample['row'], sample['column']) for sample in record['samples']}
        pixels = [point for point in trial.ordinary if point not in tested][:count]
    if not pixels:
        return False
    check_budget('focus_before_iterative_feedback_batch')
    begin = time.perf_counter_ns()
    current = len(stats['batches'])
    first = len(record['samples'])
    prior_hits = record['hits']
    source_count, seed_count = len(trial.trace['sources']), len(trial.trace['seed_samples'])
    before_excluded = trial.trace['excluded_centres']
    _localized_sample_batch(prepared, mask, trial.camera, pixels, record, localized, check_budget)
    probe_ns = time.perf_counter_ns() - begin
    stats['probe_ns'] += probe_ns
    stats[phase + '_samples'] += len(pixels)
    tested = record['samples'][first:]
    trial.spans = _foreground_remaining_spans(trial.spans, tested)
    if not first and scout:
        # Keep the original two batches for a nearly complete early view.
        # A missed point is insufficient reason to move an otherwise useful
        # pose ahead of another camera's existing early result.
        trial.almost_visible = len(pixels) == _FOCUS_ITERATIVE_BATCH_SIZE and record['hits'] >= len(pixels) - 1
    after_samples = _foreground_trial_size(trial)
    update_state = 'not_needed'
    prepare_ns = 0
    if (record['hits'] < _MIN_SURFACE_PIXELS and record['state'] != 'sampler_unavailable'
            and not trial.stopped_geometry and not (trial.almost_visible and not first)
            and localized['samples_checked'] < _FOCUS_LOCALIZED_SAMPLE_LIMIT):
        start_prepare = time.perf_counter_ns()
        update_state = 'processed'
        try:
            _foreground_update(prepared, mask, trial, stats, current, check_budget)
        except _SideChannelLimit as error:
            update_state = str(error)
            trial.stopped_geometry = True
        prepare_ns = time.perf_counter_ns() - start_prepare
        stats['prepare_ns'] += prepare_ns
    trial.trace['surviving_centres'] = _foreground_trial_size(trial)
    stats['batches'].append(dict(batch_index=current, candidate=trial.camera['name'], phase=phase,
        sample_range=[first, len(record['samples'])], source_range=[source_count, len(trial.trace['sources'])],
        seed_range=[seed_count, len(trial.trace['seed_samples'])], update_state=update_state,
        available_before=available, available_after_samples=after_samples,
        available_after_update=trial.trace['surviving_centres'],
        excluded_centres=trial.trace['excluded_centres'] - before_excluded,
        hits_in_batch=record['hits'] - prior_hits, candidate_hits=record['hits'],
        total_samples=localized['samples_checked'], reserved_samples=reserved, prepare_ns=prepare_ns, probe_ns=probe_ns))
    return True


def _refine_rectangular_interior(prepared, mask, trial, localized, stats, check_budget):
    """Spend the final sample reservation on interior centres of an existing pose."""
    check_budget('focus_before_rectangular_interior')
    proof = dict(state='not_certified', candidate=trial.camera['name'], faces_scanned=0,
                 face_limit=_FOCUS_CROSS_PLANE_FACE_LIMIT, blocked_sources=[],
                 initial_span_checks=stats['span_checks'], initial_scanlines=stats['scanlines_checked'],
                 previous_local_samples=localized['samples_checked'])
    localized['interior_refinement'] = proof
    started = time.perf_counter_ns()
    by_row = {}
    for row, first, last in trial.spans:
        by_row.setdefault(row, []).append((first, last))
    try:
        if trial.projection is None:
            return False
        displayed_faces = sum(len(mesh.faces) for mesh, visible in zip(prepared.meshes, mask, strict=True) if visible)
        if displayed_faces > _FOCUS_CROSS_PLANE_FACE_LIMIT:
            raise _SideChannelLimit('face_limit')
        size = trial.camera['size_px'][0]
        view, projection, target, support = trial.projection
        selected, = prepared.source_triangle_indices
        for owner, mesh in enumerate(prepared.meshes):
            if not mask[owner]:
                continue
            points = {}
            for row, face in enumerate(mesh.faces):
                if (owner, row) == (prepared.object_index, selected):
                    continue
                check_budget('focus_rectangular_interior_face')
                proof['faces_scanned'] += 1
                for vertex in map(int, face):
                    if vertex not in points:
                        points[vertex] = vector(mesh.vertices[vertex].tolist())
                projected = _foreground_depth_triangle(tuple(points[int(i)] for i in face), view, projection, size)
                if projected is None:
                    continue
                candidate = {}
                front = _foreground_clip_depth(support, target, projected, size, candidate)
                if not front:
                    continue
                blocked = _localized_pixel_spans(front, size, stats, check_budget, foreground=True)
                removed = _foreground_exclude(by_row, blocked, stats, check_budget)
                if removed:
                    proof['blocked_sources'].append(dict(object_index=owner, source_triangle_index=row,
                        excluded_spans=removed, **candidate))
        retained = [(row, first, last) for row, intervals in by_row.items() for first, last in intervals]
        potential = sum(last - first + 1 for _, first, last in retained)
        proof.update(remaining_pixel_centres=potential, state='insufficient_interior_support')
        if potential + trial.record['hits'] < _MIN_SURFACE_PIXELS:
            return False
        trial.spans = retained
        trial.ordinary = _localized_pixel_order(retained, _FOCUS_LOCALIZED_SAMPLE_LIMIT)
        proof.update(state='ready', retained_spans=retained)
        return True
    except (ArithmeticError, _SideChannelLimit) as error:
        proof['state'] = str(error)
        return False
    finally:
        proof.update(span_checks=stats['span_checks'] - proof['initial_span_checks'],
                     scanlines_checked=stats['scanlines_checked'] - proof['initial_scanlines'], **_interval(started))


def _probe_foreground_feedback(prepared, mask, trials, localized, check_budget, *, refine_interior=False):
    started = time.perf_counter_ns()
    binding = {key: prepared.binding[key] for key in (
        'capture_state', 'scene_revision', 'binding_sha256', 'display_identity', 'ordered_geometry_sha256')}
    stats = dict(state='insufficient', binding=binding, candidates={}, batches=[], faces_checked=0, scanlines_checked=0,
                 span_checks=0, certified_faces=0, proofs_checked=0, scout_samples=0, feedback_samples=0,
                 ordinary_remainder_samples=0, batch_limit=_FOCUS_ITERATIVE_BATCH_SIZE,
                 owner_limit=_FOCUS_FOREGROUND_OWNER_LIMIT, face_limit=_FOCUS_FOREGROUND_FACE_LIMIT,
                 scanline_limit=_FOCUS_FOREGROUND_SCANLINE_LIMIT, span_check_limit=_FOCUS_FOREGROUND_SPAN_CHECK_LIMIT,
                 proof_limit=_FOCUS_FOREGROUND_PROOF_LIMIT,
                 prepare_ns=0, probe_ns=0, elapsed_ns=0)
    localized['foreground_feedback'] = stats
    for trial in trials:
        stats['candidates'][trial.camera['name']] = trial.trace

    single_view = len(trials) == 1

    def allocation_state():
        remaining = _FOCUS_LOCALIZED_SAMPLE_LIMIT - localized['samples_checked']
        candidates = []
        for trial in trials:
            pending = _foreground_trial_size(trial)
            hits = trial.record['hits']
            excluded = trial.trace['excluded_centres']
            sampler_available = trial.record['state'] != 'sampler_unavailable'
            possible = min(remaining, pending)
            feasible = sampler_available and possible > 0 and hits + possible >= _MIN_SURFACE_PIXELS
            candidates.append(dict(candidate=trial.camera['name'], pending_centres=pending, hits=hits,
                excluded_centres=excluded, sampler_available=sampler_available, feasible=feasible,
                enumerable=feasible and excluded > 0 and pending <= remaining))
        return dict(remaining_samples=remaining, candidates=candidates)

    def probe(trial, *, scout, allocation, reason):
        tested = _foreground_probe_batch(prepared, mask, trial, localized, stats,
                                         scout=scout, reserved=0, check_budget=check_budget)
        if tested:
            stats['batches'][-1]['allocation'] = dict(allocation, reason='single_view' if single_view else reason)
            if trial.record['hits'] >= _MIN_SURFACE_PIXELS:
                localized['selected_candidate'] = trial.camera['name']
                stats['state'] = localized['state'] = trial.record['state'] = 'matched'
        return tested

    # Trials already have enough supported centres to enter the search.
    # Keep both original scouts when there is no other camera to compare.
    scout_rounds = 2 if single_view else 1
    for trial in trials:
        for _ in range(scout_rounds):
            if (not probe(trial, scout=True, allocation=allocation_state(), reason='scout_order')
                    or localized['selected_candidate'] is not None):
                break
        if localized['selected_candidate'] is not None:
            break
    while localized['selected_candidate'] is None:
        # Prefer a proven reduction whose remaining addresses fit the shared
        # budget. This is a chance to finish checking, not a visibility claim.
        allocation = allocation_state()
        ranked = sorted(zip(trials, allocation['candidates'], strict=True),
                        key=lambda row: (not row[1]['enumerable'], -row[1]['hits'], -row[1]['excluded_centres']))
        if (refine_interior and not single_view and allocation['remaining_samples'] == _MIN_SURFACE_PIXELS
                and all(entry['hits'] < _MIN_SURFACE_PIXELS - _FOCUS_ITERATIVE_BATCH_SIZE for _, entry in ranked)):
            leading = next((trial for trial, entry in ranked if entry['feasible']), None)
            if leading is not None and _refine_rectangular_interior(prepared, mask, leading, localized, stats, check_budget):
                if probe(leading, scout=False, allocation=allocation_state(), reason='interior_support'):
                    continue
        for trial, entry in ranked:
            reason = 'enumerable_view' if entry['enumerable'] else 'baseline_rank'
            if probe(trial, scout=False, allocation=allocation, reason=reason):
                break
        else:
            break
    check_budget('focus_after_foreground_feedback')
    stats['elapsed_ns'] = time.perf_counter_ns() - started


def _probe_localized_partial(prepared, mask, cameras, pending, rectangular, uniform_votes, check_budget):
    started = time.perf_counter_ns()
    check_budget('focus_before_localized_probes')
    stats = dict(state='insufficient', sample_limit=_FOCUS_LOCALIZED_SAMPLE_LIMIT,
                 minimum_hits=_MIN_SURFACE_PIXELS, samples_checked=0, scanlines_checked=0,
                 selected_candidate=None, candidates={},
                 uniform_poses={camera['name']: camera for camera in cameras}, uniform_votes=uniform_votes.copy(),
                 setup_ns=0, sample_ns=0, elapsed_ns=0)
    rectangular['localized_probe'] = stats
    trials = []
    for camera in cameras:
        name = camera['name']
        window, _ = pending[name]
        if not window.limits:
            continue
        if len(stats['candidates']) == _FOCUS_LOCALIZED_VIEW_LIMIT:
            break
        record = dict(pose=camera, projected_support_xy_px_exact=[], eligible_pixel_centres=0,
                      samples=[], hits=0, state='unavailable')
        stats['candidates'][name] = record
        slopes = tuple(map(Fraction, rectangular['candidates'][name]['checked_camera_slopes_exact']))
        try:
            polygon = _localized_patch_polygon(window, camera, prepared.region_mesh.vertices, slopes, check_budget)
            if not polygon:
                continue
            record['projected_support_xy_px_exact'] = [list(map(str, p)) for p in polygon]
            spans = _localized_pixel_spans(polygon, camera['size_px'][0], stats, check_budget)
        except _SideChannelLimit as error:
            record['state'] = str(error)
            continue
        count = sum(right - left + 1 for _, left, right in spans)
        record['eligible_pixel_centres'] = count
        record['state'] = 'too_few_support_centres'
        if count >= _MIN_SURFACE_PIXELS:
            record['state'] = 'ready'
            ordinary = _localized_pixel_order(spans, _FOCUS_LOCALIZED_SAMPLE_LIMIT)
            trials.append(_ForegroundTrial(camera, polygon, spans, record, ordinary))
    stats['setup_ns'] = time.perf_counter_ns() - started
    if trials:
        _probe_foreground_feedback(prepared, mask, trials, stats, check_budget, refine_interior=True)
    else:
        stats['state'] = 'no_eligible_centres'
    check_budget('focus_after_localized_probes')
    stats['elapsed_ns'] = time.perf_counter_ns() - started


def _probe_rectangular_channel(prepared, normal, poses, world_bounds, inputs, throat_paths, remaining, probe, mask,
                               check_budget):
    started = time.perf_counter_ns()
    stats = dict(state='no_supported_direction', paths=[], candidates={}, wall_faces_admitted=0,
                 wall_faces_checked=0, layers_checked=0, target_layer_pairs_checked=0,
                 proposed_directions=0, numeric_direction_rejections=0, probe_views=0, probe_samples=0,
                 proposal_ns=0, probe_ns=0)
    vertices = prepared.region_mesh.vertices
    proposals = []
    for path_id, first, second, rows in inputs:
        index = throat_paths[path_id]['object_index']
        path = dict(channel_path_index=path_id, object_index=index, state='unsupported_rectangle',
                    wall_source_triangle_indices=rows, wall_faces_checked=0, layers_checked=0,
                    target_layer_pairs_checked=0)
        stats['paths'].append(path)
        try:
            window = _rectangular_channel_window(prepared.meshes[index], first, second, rows, vertices,
                                                  path, stats, check_budget)
            if window is None:
                continue
            (lo_u, hi_u), (lo_v, hi_v) = window.slopes
            cu, cv = (lo_u + hi_u) / 2, (lo_v + hi_v) / 2
            score = float((hi_u - lo_u) * (hi_v - lo_v))
            for x, y in ((cu, cv), ((cu + lo_u) / 2, cv), (cu, (cv + lo_v) / 2)):
                ray = np.asarray([float(a * x + b * y + c) for a, b, c in zip(*window.basis, strict=True)])
                length = math.hypot(*ray)
                if length > 0 and math.isfinite(length):
                    proposals.append((score, ray / length, window, len(stats['paths']) - 1))
        except _SideChannelLimit:
            path['state'] = 'coordinate_limit'
        except (OverflowError, FloatingPointError, KeyError):
            path['state'] = 'unsupported_numeric_or_rim'
    existing = [np.asarray(pose['target_to_eye_unit']) for pose in poses]
    directions, pending = [], {}
    for _, ray, window, path_idx in sorted(proposals, key=lambda row: -row[0]):
        if np.dot(ray, normal) <= 1e-8 or any(np.linalg.norm(ray - old) <= 1e-12 for old in existing):
            continue
        name = f'RECTANGULAR_CHANNEL_{len(directions)}'
        directions.append((name, ray.tolist()))
        pending[name] = window, path_idx
        existing.append(ray)
        if len(directions) == remaining:
            break
    stats['proposed_directions'] = len(directions)
    stats['proposal_ns'] = time.perf_counter_ns() - started
    check_budget('focus_after_rectangular_channel_proposal')
    if not directions:
        states = {p['state'] for p in stats['paths']}
        if len(states) == 1:
            stats['state'], = states
        return {}, stats
    started = time.perf_counter_ns()
    try:
        cameras = _observation_target_cameras(vertices.tolist(), world_bounds, directions=directions)['views']
    except BlenderHostError:
        stats['state'] = 'camera_unavailable'
        return {}, stats
    ready = []
    for camera in cameras:
        check_budget('focus_rectangular_channel_camera_check')
        name = camera['name']
        window, path_idx = pending[name]
        proof = _rectangular_camera_evidence(window, camera['target_to_eye_unit'])
        if proof is None:
            stats['numeric_direction_rejections'] += 1
            continue
        ready.append(camera)
        stats['candidates'][name] = dict(path_index=path_idx, object_index=stats['paths'][path_idx]['object_index'],
                                         **proof)
        path = stats['paths'][path_idx]
        if path['state'] == 'partial_slope_window':
            stats['candidates'][name]['proposal_scope'] = 'partial_source'
            stats['candidates'][name]['anchor_barycentric_exact'] = path['partial_source']['anchor_barycentric_exact']
    votes = probe(ready) if ready else {}
    poses.extend(ready)
    stats['state'] = ('sampled' if len(votes) == len(ready) else 'probe_incomplete') if ready else 'numeric_direction'
    stats['probe_ns'] = time.perf_counter_ns() - started
    stats['probe_views'] = len(votes)
    stats['probe_samples'] = len(votes) * _SPARSE_GRID_SIZE ** 2
    if (ready and len(votes) == len(ready) and not any(votes.values())
            and len(prepared.source_triangle_indices) == 1 and any(pending[p['name']][0].limits for p in ready)):
        _probe_localized_partial(prepared, mask, ready, pending, stats, votes, check_budget)
    return votes, stats


def _focus_proposal_scope(prepared, normal, mask, bounds, face_count, reference_index, check_budget):
    """Keep every box that could meet a forward ray from the current source."""
    started = time.perf_counter_ns()
    check_budget('focus_before_proposal_scope')
    scope = dict(schema='directed-focus-forward-proposal-geometry-v1',
                 binding={key: prepared.binding[key] for key in ('document_epoch', 'capture_state', 'scene_revision',
                                                                  'ordered_geometry_sha256', 'display_identity')},
                 target_object_index=prepared.object_index, reference_object_index=reference_index,
                 source_triangle_indices=list(prepared.source_triangle_indices),
                 roundoff_guard_bits=_FOCUS_PROPOSAL_SCOPE_GUARD_BITS, face_limit=_FOCUS_APERTURE_FACE_LIMIT,
                 displayed_face_count=face_count, proposal_face_count=face_count, objects=[])
    scope['binding']['region_id'] = prepared.region_ref['region_id']
    projection = None
    try:
        direction = vector(normal)
        if not any(direction):
            raise ValueError('zero_proposal_normal')
        vertices = prepared.region_mesh.vertices
        with np.errstate(over='raise', invalid='raise'):
            anchor = vector(((vertices / len(vertices)).sum(axis=0)).tolist())
        origins = (*map(vector, vertices.tolist()), anchor)
        lower = min(dot(direction, point) for point in origins)
        scale = max(Fraction(1), *(abs(value) for point in origins for value in point))
        _side_channel_check_coordinates((*origins, direction, (lower, scale)))
        projection = direction
        normal_scale = sum(map(abs, direction))
        scope.update(normal_world_exact=list(map(str, direction)), nominal_anchor_world_m_exact=list(map(str, anchor)),
                     target_lower_projection_exact=str(lower))
    except (ArithmeticError, ValueError, _SideChannelLimit):
        pass

    proposal_mask = list(mask)
    for index, (mesh, visible, corners) in enumerate(zip(prepared.meshes, mask, bounds, strict=True)):
        check_budget('focus_proposal_scope_object')
        row = dict(object_index=index, face_count=len(mesh.faces), state='uncertain')
        scope['objects'].append(row)
        if not visible:
            row['state'] = 'hidden'
        elif index == prepared.object_index:
            row['state'] = 'task_target'
        elif index == reference_index:
            row['state'] = 'task_reference'
        elif projection is not None:
            try:
                low, high = map(vector, corners)
                if any(a > b for a, b in zip(low, high, strict=True)):
                    continue
                upper = sum(n * (b if n >= 0 else a) for n, a, b in zip(projection, low, high, strict=True))
                bound_scale = max(scale, *map(abs, low), *map(abs, high))
                guard = bound_scale * normal_scale / (1 << _FOCUS_PROPOSAL_SCOPE_GUARD_BITS)
                _side_channel_check_coordinates((low, high, (upper, guard)))
            except (ArithmeticError, ValueError, _SideChannelLimit):
                continue
            # Every permitted proposal ray runs forward. A strictly rear
            # box cannot contain its aperture; keep the exact display mask
            # for camera fitting, every depth check, and final rendering.
            row.update(upper_projection_exact=str(upper), roundoff_guard_exact=str(guard), state='retained')
            if upper + guard < lower:
                row['state'] = 'strictly_behind'
                proposal_mask[index] = False
                scope['proposal_face_count'] -= len(mesh.faces)
    check_budget('focus_after_proposal_scope')
    scope['state'] = ('uncertain_target' if projection is None else 'filtered'
                      if scope['proposal_face_count'] < face_count else 'no_strictly_behind_objects')
    scope.update(_interval(started))
    return tuple(proposal_mask), scope


def _occluder_target_projection(prepared, pose):
    view, projection = (tuple(tuple(map(Fraction, row)) for row in pose[key][:3])
                        for key in ('view_matrix', 'projection_matrix'))
    vertices = tuple(map(vector, prepared.region_mesh.vertices.tolist()))
    triangle = _foreground_depth_triangle(vertices, view, projection, pose['size_px'][0])
    if triangle is None or min(triangle[1]) <= 0 or any(not -1 < z < 1 for z in triangle[3]):
        return None
    return triangle


def _occluder_frame_seeds(prepared, mask, scene_frame, stats, check_budget):
    frame, buffers = scene_frame
    pose = frame['pose']
    target = _occluder_target_projection(prepared, pose)
    if target is None:
        return {}
    spans = _localized_pixel_spans(target[0], pose['size_px'][0], stats, check_budget)
    if not spans:
        return {}
    offsets = prepared.images._patch_mapping['arrays']['face_patch_offsets']
    selected, = prepared.source_triangle_indices
    seeds = {}
    for row, col in _localized_pixel_order(spans, _FOCUS_OCCLUDER_FRAME_POINTS):
        check_budget('focus_occluder_frame_seeds')
        owner = int(buffers['owners'][row, col])
        source_face = int(buffers['triangle_ids'][row, col])
        actual_depth = float(buffers['depth'][row, col])
        expected = _foreground_depth_at(target, (Fraction(2 * col + 1, 2), Fraction(2 * row + 1, 2)))
        receipt = dict(row=row, column=col, target_depth_m_exact=str(expected), state='no_verified_foreground')
        stats['frame_points'].append(receipt)
        if not 0 <= owner < len(mask) or not mask[owner] or not math.isfinite(actual_depth) or actual_depth <= 0:
            continue
        source = source_face - int(offsets[owner])
        if not 0 <= source < len(prepared.meshes[owner].faces):
            continue
        receipt.update(owner_object_index=owner, owner_source_triangle_index=source, depth_m=actual_depth)
        if (owner, source) == (prepared.object_index, selected):
            receipt['state'] = 'selected_source'
            continue
        depth = Fraction(actual_depth)
        guard = max(Fraction(1), expected, depth) / (1 << 36)
        if expected - depth > guard:
            receipt['state'] = 'verified_foreground'
            seeds.setdefault(owner, {}).setdefault(source, len(stats['frame_points']) - 1)
    return seeds


def _occluder_component(seed, faces, incidence, check_budget, *, allowed=None):
    queue = [seed]
    visited = {seed}
    for row in queue:
        check_budget('focus_occluder_linked_component')
        for a, b in _side_channel_sides(faces[row]):
            if a == b:
                raise _SideChannelLimit('degenerate_component_edge')
            adjacent = incidence[tuple(sorted((a, b)))]
            if len(adjacent) > 2:
                raise _SideChannelLimit('nonmanifold_component')
            for other in adjacent:
                if other in visited or allowed is not None and other not in allowed:
                    continue
                if len(queue) >= _FOCUS_OCCLUDER_COMPONENT_FACE_LIMIT:
                    raise _SideChannelLimit('component_face_limit')
                queue.append(other)
                visited.add(other)
    return queue


def _occluder_support_rays(mesh, faces, component, targets, normal, path, stats, check_budget, *, incidence=None):
    indices = sorted({i for face in component for i in faces[face]})
    points = {i: vector(mesh.vertices[i].tolist()) for i in indices}
    _side_channel_check_coordinates((*points.values(), *targets, normal))
    height = min(dot(normal, point) for point in points.values()) - max(dot(normal, point) for point in targets)
    scale = max(Fraction(1), *(abs(x) for point in (*points.values(), *targets) for x in point))
    guard = scale * sum(map(abs, normal)) / (1 << 40)
    path.update(axial_clearance_exact=str(height), axial_guard_exact=str(guard))
    if height <= guard:
        path['state'] = 'no_strict_axial_clearance'
        return []
    # Only actual linked mesh edges can nominate a view. A supporting edge
    # needs every component vertex on one side and some strictly inside,
    # which an ordinary triangulation diagonal does not satisfy.
    seen = set()
    rays = []
    patch_faces = set(component) if incidence is not None else None
    for row in component:
        for a, b in _side_channel_sides(faces[row]):
            edge = tuple(sorted((a, b)))
            if edge in seen:
                continue
            seen.add(edge)
            outside = cross(subtract(points[edge[1]], points[edge[0]]), normal)
            tangent_extent = max(map(abs, outside))
            if not tangent_extent or incidence is not None and tangent_extent <= guard:
                continue
            check_budget('focus_occluder_support_edge')
            if stats['support_checks'] + len(points) > _FOCUS_OCCLUDER_SUPPORT_LIMIT:
                path['state'] = 'support_limit'
                return []
            stats['support_checks'] += len(points)
            levels = [dot(outside, subtract(point, points[edge[0]])) for point in points.values()]
            if min(levels) == 0 < max(levels):
                outside = tuple(-x for x in outside)
            elif not min(levels) < 0 == max(levels):
                continue
            target_levels = [dot(outside, point) for point in targets]
            lo, hi = min(target_levels), max(target_levels)
            delta = dot(outside, points[edge[0]]) - lo
            lateral_guard = scale * sum(map(abs, outside)) / (1 << 40)
            if delta <= lateral_guard:
                continue
            # Clear the outer edge at the nearest axial extent of the entire
            # connected occluder, with one target width of lateral clearance.
            tangent_ratio = (delta + hi - lo + lateral_guard) * dot(normal, normal) / (height * dot(outside, outside))
            direction = tuple(x + tangent_ratio * y for x, y in zip(normal, outside, strict=True))
            _side_channel_check_coordinates((direction, (height, delta, lateral_guard), outside))
            extent = max(map(abs, direction))
            ray = [float(x / extent) for x in direction]
            score = float(dot(normal, vector(ray))) / math.hypot(*ray)
            detail = dict(edge_vertex_indices=list(edge), edge_source_triangle_index=row,
                          outward_world_exact=list(map(str, outside)), required_lateral_exact=str(delta),
                          lateral_guard_exact=str(lateral_guard), target_lateral_width_exact=str(hi - lo),
                          proposed_ray_world_exact=list(map(str, direction)))
            if incidence is not None:
                detail.update(edge_incident_patch_source_indices=[n for n in incidence[edge] if n in patch_faces],
                              edge_incident_component_source_indices=incidence[edge])
            rays.append((score, ray, outside, height, delta + lateral_guard, detail))
    path['state'] = 'support_edges' if rays else 'no_supporting_exterior_edge'
    return rays


def _focus_occluder_edge_view(prepared, normal, mask, bounds, poses, scene_frame, samples_used, work, check_budget):
    check_budget('focus_before_occluder_edge_view')
    started = time.perf_counter_ns()
    frame, _ = scene_frame
    stats = dict(schema='directed-focus-occluder-edge-v1', state='no_verified_foreground', frame_points=[],
                 components=[], candidates={}, scanlines_checked=0, mesh_faces_scanned=0, support_checks=0,
                 previous_local_samples=samples_used, edge_local_samples=0,
                 frame_point_limit=_FOCUS_OCCLUDER_FRAME_POINTS, view_limit=_FOCUS_OCCLUDER_VIEW_LIMIT,
                 mesh_face_limit=_FOCUS_OCCLUDER_MESH_FACE_LIMIT, component_face_limit=_FOCUS_OCCLUDER_COMPONENT_FACE_LIMIT,
                 support_check_limit=_FOCUS_OCCLUDER_SUPPORT_LIMIT,
                 first_frame={key: frame[key] for key in ('frame_identity', 'image_ref', 'arrays_sha256',
                                                           'host_binding_sha256', 'display_identity', 'source_revision')},
                 source_ref=prepared.region_ref)
    forward = vector(normal)
    targets = tuple(map(vector, prepared.region_mesh.vertices.tolist()))
    proposals = []
    patch_sources = []
    try:
        seeds = _occluder_frame_seeds(prepared, mask, scene_frame, stats, check_budget)
    except (ArithmeticError, _SideChannelLimit):
        seeds = {}
        stats['state'] = 'target_projection_uncertain'
    for owner, rows in seeds.items():
        mesh = prepared.meshes[owner]
        stats['state'] = 'no_supported_edge'
        if stats['mesh_faces_scanned'] + len(mesh.faces) > _FOCUS_OCCLUDER_MESH_FACE_LIMIT:
            stats['components'].append(dict(object_index=owner, state='mesh_face_limit'))
            continue
        stats['mesh_faces_scanned'] += len(mesh.faces)
        faces, incidence, _ = _foreground_mesh_edges(mesh, check_budget)
        visited = set()
        for source, sample_index in rows.items():
            if source in visited:
                continue
            path = dict(object_index=owner, seed_source_triangle_index=source, frame_point_index=sample_index)
            index = len(stats['components'])
            stats['components'].append(path)
            try:
                component = _occluder_component(source, faces, incidence, check_budget)
            except _SideChannelLimit as error:
                path['state'] = str(error)
                break
            visited.update(component)
            try:
                path['source_triangle_indices'] = component
                rays = _occluder_support_rays(mesh, faces, component, targets, forward, path, stats, check_budget)
                proposals.extend((*row, index) for row in rays)
                if path['state'] == 'no_strict_axial_clearance':
                    patch_sources.append((index, faces, incidence, rows))
            except (ArithmeticError, _SideChannelLimit) as error:
                path['state'] = str(error)
    alternative = _probe_occluder_rays(prepared, normal, mask, bounds, poses, forward, proposals,
                                      samples_used, stats, started, check_budget, limit=_FOCUS_OCCLUDER_VIEW_LIMIT)
    remaining_views = _FOCUS_OCCLUDER_VIEW_LIMIT - stats['nominated_directions']
    used = samples_used + stats['edge_local_samples']
    if (alternative is None and patch_sources and remaining_views > 0
            and _FOCUS_LOCALIZED_SAMPLE_LIMIT - used >= _MIN_SURFACE_PIXELS):
        alternative = _focus_occluder_patch_view(
            prepared, normal, mask, bounds, poses, forward, targets, patch_sources, stats,
            used, remaining_views, check_budget)
        if alternative is not None:
            stats['state'] = 'matched'
            stats['selected_candidate'] = alternative['name']
    used = samples_used + stats['edge_local_samples']
    if alternative is None and _FOCUS_LOCALIZED_SAMPLE_LIMIT - used >= _MIN_SURFACE_PIXELS:
        alternative = _focus_occluder_continuation(prepared, mask, bounds, forward, targets, stats,
                                                   used, check_budget)
        if alternative is not None:
            stats['state'] = 'matched'
            stats['selected_candidate'] = alternative['name']
    used = samples_used + stats['edge_local_samples']
    if alternative is None and _FOCUS_LOCALIZED_SAMPLE_LIMIT - used >= _MIN_SURFACE_PIXELS:
        alternative = _focus_occluder_cross_plane(prepared, mask, bounds, poses, forward, targets, stats,
                                                  used, check_budget)
        if alternative is not None:
            stats['state'] = 'matched'
            stats['selected_candidate'] = alternative['name']
    stats.update(_interval(started))
    work.update(focus_occluder_frame_points=len(stats['frame_points']),
                focus_occluder_support_checks=stats['support_checks'],
                focus_occluder_edge_probe_samples=stats['edge_local_samples'])
    if 'patch_fallback' in stats:
        work['focus_occluder_patch_probe_samples'] = stats['patch_fallback']['edge_local_samples']
    if 'continuation' in stats:
        work['focus_occluder_continuation_probe_samples'] = stats['continuation']['edge_local_samples']
    if 'cross_plane' in stats:
        cross_plane = stats['cross_plane']
        work['focus_occluder_cross_plane_probe_samples'] = cross_plane['edge_local_samples']
        if 'geometry_scope' in cross_plane:
            scope = cross_plane['geometry_scope']
            work.update(focus_occluder_cross_plane_scope_faces=cross_plane['input_faces'],
                        focus_occluder_cross_plane_cheap_faces=scope['cheap_face_visits'],
                        focus_occluder_cross_plane_detailed_faces=cross_plane['faces_scanned'],
                        focus_occluder_cross_plane_excluded_faces=scope['object_rejected_faces']
                        + scope['partition_rejected_faces'])
        if 'tessellation' in cross_plane:
            tessellation = cross_plane['tessellation']
            work.update(focus_occluder_tessellation_source_faces=tessellation['source_faces_checked'],
                        focus_occluder_tessellation_covered_faces=tessellation['covered_source_faces'],
                        focus_occluder_tessellation_analytic_faces=len(tessellation['analytic_rows']))
            if 'original_contour_scope' in tessellation:
                work['focus_occluder_tessellation_indexed_faces'] = tessellation['original_contour_scope']['faces_indexed']
    return alternative, stats


def _occluder_forward_rows(mesh, faces, component, forward, target_plane, guard, check_budget):
    keep = set()
    projection = {}
    for row in component:
        check_budget('focus_occluder_patch_classification')
        for vertex in faces[row]:
            if vertex not in projection:
                projection[vertex] = dot(forward, vector(mesh.vertices[vertex].tolist()))
        if all(projection[v] - target_plane > guard for v in faces[row]):
            keep.add(row)
    return keep


def _focus_occluder_patch_view(prepared, normal, mask, bounds, poses, forward, targets, sources, whole,
                               samples_used, view_limit, check_budget):
    check_budget('focus_before_occluder_patch')
    started = time.perf_counter_ns()
    stats = dict(schema='strict-forward-seed-patch-v1', state='no_supported_patch', components=[], candidates={},
                 rows_checked=0, row_check_limit=_FOCUS_OCCLUDER_PATCH_ROW_LIMIT, view_limit=view_limit,
                 scanlines_checked=whole['scanlines_checked'], support_checks=whole['support_checks'],
                 previous_local_samples=samples_used, edge_local_samples=0)
    whole['patch_fallback'] = stats
    proposals = []
    target_plane = max(dot(forward, point) for point in targets)
    for parent_index, faces, incidence, seeds in sources:
        parent = whole['components'][parent_index]
        owner = parent['object_index']
        mesh = prepared.meshes[owner]
        component = parent['source_triangle_indices']
        if stats['rows_checked'] + len(component) > _FOCUS_OCCLUDER_PATCH_ROW_LIMIT:
            stats['components'].append(dict(object_index=owner, parent_component_index=parent_index, state='row_limit'))
            continue
        guard = Fraction(parent['axial_guard_exact'])
        keep = _occluder_forward_rows(mesh, faces, component, forward, target_plane, guard, check_budget)
        stats['rows_checked'] += len(component)
        visited = set()
        for seed, sample_index in seeds.items():
            if seed not in keep or seed in visited:
                continue
            patch = dict(object_index=owner, parent_component_index=parent_index,
                         seed_source_triangle_index=seed, frame_point_index=sample_index,
                         classification_guard_exact=str(guard), target_plane_support_exact=str(target_plane))
            index = len(stats['components'])
            stats['components'].append(patch)
            try:
                connected = _occluder_component(seed, faces, incidence, check_budget, allowed=keep)
            except _SideChannelLimit as error:
                patch['state'] = str(error)
                break
            visited.update(connected)
            patch['source_triangle_indices'] = connected
            try:
                rays = _occluder_support_rays(mesh, faces, connected, targets, forward, patch, stats, check_budget,
                                               incidence=incidence)
                proposals.extend((*ray, index) for ray in rays)
            except (ArithmeticError, _SideChannelLimit) as error:
                patch['state'] = str(error)
    old_cameras = [entry['pose'] for entry in whole['candidates'].values()]
    alternative = _probe_occluder_rays(prepared, normal, mask, bounds, [*poses, *old_cameras], forward, proposals,
                                      samples_used, stats, started, check_budget, prefix='OCCLUDER_PATCH', limit=view_limit)
    whole['scanlines_checked'] = stats['scanlines_checked']
    whole['support_checks'] = stats['support_checks']
    whole['edge_local_samples'] += stats['edge_local_samples']
    stats.update(_interval(started))
    check_budget('focus_after_occluder_patch')
    return alternative


def _occluder_continuation_leads(prepared, mask, whole, check_budget):
    seen = set()
    for source, stage in (('whole', whole), ('patch_fallback', whole.get('patch_fallback', {}))):
        for batch in stage.get('foreground_feedback', {}).get('batches', ()):
            check_budget('focus_occluder_continuation_lead')
            name = batch['candidate']
            previous = stage['candidates'][name]
            start, stop = batch['sample_range']
            if previous['hits'] or stop - start != _FOCUS_ITERATIVE_BATCH_SIZE:
                continue
            samples = previous['samples'][start:stop]
            owner = samples[0].get('owner_object_index')
            row = samples[0].get('owner_source_triangle_index')
            if owner is None or not 0 <= owner < len(mask) or not mask[owner] or row is None:
                continue
            if not 0 <= row < len(prepared.meshes[owner].faces):
                continue
            key = name, owner, row
            if key in seen:
                continue
            parent = stage['components'][previous['component_index']]
            if owner == parent['object_index'] and row in parent['source_triangle_indices']:
                continue
            if any((p.get('owner_object_index'), p.get('owner_source_triangle_index')) != (owner, row)
                   or not math.isfinite(p.get('depth_m', math.inf)) or p['depth_m'] <= 0 for p in samples):
                continue
            try:
                target = _occluder_target_projection(prepared, previous['pose'])
            except (ArithmeticError, _SideChannelLimit):
                continue
            if target is None:
                continue
            points = []
            for sample in samples:
                pixel = Fraction(2 * sample['column'] + 1, 2), Fraction(2 * sample['row'] + 1, 2)
                expected = _foreground_depth_at(target, pixel)
                depth = Fraction(sample['depth_m'])
                if expected - depth <= max(Fraction(1), expected, depth) / (1 << 36):
                    break
                points.append(dict(sample, target_depth_m_exact=str(expected)))
            else:
                seen.add(key)
                yield dict(preceding_stage=source, preceding_candidate=name, preceding_batch_index=batch['batch_index'],
                           sample_range=[start, stop], object_index=owner, source_triangle_index=row, samples=points), previous, parent


def _occluder_continuation_geometry(prepared, lead, previous, forward, targets, whole, stats, check_budget):
    mesh = prepared.meshes[lead['object_index']]
    row = lead['source_triangle_index']
    if whole['mesh_faces_scanned'] + len(mesh.faces) > _FOCUS_OCCLUDER_MESH_FACE_LIMIT:
        raise _SideChannelLimit('mesh_face_limit')
    whole['mesh_faces_scanned'] += len(mesh.faces)
    stats['mesh_faces_scanned'] += len(mesh.faces)
    faces, incidence, _ = _foreground_mesh_edges(mesh, check_budget)
    component = _occluder_component(row, faces, incidence, check_budget)
    if stats['previous_rows_checked'] + stats['rows_checked'] + len(component) > _FOCUS_OCCLUDER_PATCH_ROW_LIMIT:
        raise _SideChannelLimit('row_limit')
    stats['rows_checked'] += len(component)
    points = tuple(vector(mesh.vertices[v].tolist()) for v in sorted({v for i in component for v in faces[i]}))
    scale = max(Fraction(1), *(abs(x) for point in (*points, *targets) for x in point))
    target_plane = max(dot(forward, p) for p in targets)
    axial_guard = scale * sum(map(abs, forward)) / (1 << 40)
    keep = _occluder_forward_rows(mesh, faces, component, forward, target_plane, axial_guard, check_budget)
    if row not in keep:
        raise _SideChannelLimit('seed_crosses_target_plane')
    support = _occluder_component(row, faces, incidence, check_budget, allowed=keep)
    points = tuple(vector(mesh.vertices[v].tolist()) for v in sorted({v for i in support for v in faces[i]}))
    heading = vector(previous['pose']['target_to_eye_unit'])
    normal_squared = dot(forward, forward)
    old_axial = dot(heading, forward) / normal_squared
    tangent = tuple(a - old_axial * n for a, n in zip(heading, forward, strict=True))
    tangent_squared = dot(tangent, tangent)
    height = min(dot(forward, p) for p in points) - target_plane
    reach = max(dot(tangent, p) for p in points) - min(dot(tangent, p) for p in targets)
    reach_guard = scale * sum(map(abs, tangent)) / (1 << 40)
    if not (old_axial > 0 and tangent_squared > 0 and height > axial_guard and reach > reach_guard):
        raise _SideChannelLimit('unsupported_under_patch')
    # The highest ray from the entire source must stay below the lowest
    # supported blocker point over its entire longitudinal reach.
    axial_limit = (height - axial_guard) * tangent_squared / ((reach + reach_guard) * normal_squared)
    axial = min(old_axial, axial_limit) / 2
    direction = tuple(t + axial * n for t, n in zip(tangent, forward, strict=True))
    _side_channel_check_coordinates((*points, tangent, direction, (height, reach, axial_limit)))
    lead.update(component_source_triangle_indices=component, forward_source_triangle_indices=support,
                target_plane_support_exact=str(target_plane), axial_clearance_exact=str(height),
                axial_guard_exact=str(axial_guard), reach_exact=str(reach), reach_guard_exact=str(reach_guard),
                tangent_world_exact=list(map(str, tangent)), old_axial_factor_exact=str(old_axial),
                axial_factor_limit_exact=str(axial_limit), proposed_axial_factor_exact=str(axial),
                proposed_ray_world_exact=list(map(str, direction)))
    return direction, tangent, height - axial_guard, reach + reach_guard


def _focus_occluder_continuation(prepared, mask, bounds, forward, targets, whole, samples_used, check_budget):
    check_budget('focus_before_occluder_continuation')
    started = time.perf_counter_ns()
    stats = dict(schema='observed-occluder-continuation-v1', state='no_supported_lead', attempts=[], candidates={},
                 previous_local_samples=samples_used, edge_local_samples=0, view_limit=1,
                 previous_rows_checked=whole.get('patch_fallback', {}).get('rows_checked', 0),
                 rows_checked=0, row_check_limit=_FOCUS_OCCLUDER_PATCH_ROW_LIMIT, mesh_faces_scanned=0,
                 scanlines_checked=whole['scanlines_checked'])
    for lead, previous, parent in _occluder_continuation_leads(prepared, mask, whole, check_budget):
        whole['continuation'] = stats
        stats['attempts'].append(lead)
        try:
            direction, tangent, height, reach = _occluder_continuation_geometry(
                prepared, lead, previous, forward, targets, whole, stats, check_budget)
        except (_SideChannelLimit, ArithmeticError) as error:
            lead['state'] = str(error)
            continue
        name = 'OCCLUDER_CONTINUATION_0'
        scale = max(map(abs, direction))
        try:
            camera, = _observation_target_cameras(prepared.region_mesh.vertices.tolist(), bounds,
                                                  directions=[(name, [float(r / scale) for r in direction])])['views']
            ray = vector(camera['target_to_eye_unit'])
            outward = tuple(map(Fraction, previous['outward_world_exact']))
            guard = Fraction(previous['lateral_guard_exact'])
            first_clearance = Fraction(previous['required_lateral_exact']) + guard
            first_height = Fraction(parent['axial_clearance_exact'])
            along_normal = dot(ray, forward)
            along_tangent = dot(ray, tangent)
            old_edge_slack = first_height * dot(ray, outward) - first_clearance * along_normal
            lower_slack = height * along_tangent - reach * along_normal
            lead.update(previous_edge_slack_exact=str(old_edge_slack), under_patch_slack_exact=str(lower_slack))
            if min(along_tangent, old_edge_slack, lower_slack) <= 0 or along_normal <= Fraction(1e-8):
                raise _SideChannelLimit('camera_clearance_uncertain')
            target = _occluder_target_projection(prepared, camera)
            spans = _localized_pixel_spans(target[0], camera['size_px'][0], stats, check_budget) if target else []
        except (BlenderHostError, _SideChannelLimit, ArithmeticError) as error:
            lead['state'] = str(error)
            continue
        count = sum(hi - lo + 1 for _, lo, hi in spans)
        if count < _MIN_SURFACE_PIXELS:
            lead['state'] = 'insufficient_target_footprint'
            continue
        lead['state'] = 'supported'
        record = dict(pose=camera, hits=0, samples=[], state='ready', eligible_pixel_centres=count,
                      lead_index=len(stats['attempts']) - 1)
        stats['candidates'][name] = record
        trial = _ForegroundTrial(camera, target[0], spans, record, _localized_pixel_order(spans, _FOCUS_LOCALIZED_SAMPLE_LIMIT))
        stats['proposal_ns'] = time.perf_counter_ns() - started
        alternate = _probe_occluder_trials(prepared, mask, [trial], samples_used, stats, check_budget)
        whole['scanlines_checked'] = stats['scanlines_checked']
        whole['edge_local_samples'] += stats['edge_local_samples']
        stats.update(_interval(started))
        return alternate
    if stats['attempts']:
        whole['scanlines_checked'] = stats['scanlines_checked']
        stats.update(_interval(started))
    return None


def _cross_plane_evidence(whole):
    frame = [dict(object_index=path['object_index'], source_triangle_index=path['seed_source_triangle_index'],
                  frame_point_index=path['frame_point_index'])
             for path in whole['components'] if path['state'] == 'no_strict_axial_clearance']
    later = [dict(preceding_stage=lead['preceding_stage'], preceding_candidate=lead['preceding_candidate'],
                  preceding_batch_index=lead['preceding_batch_index'], sample_range=lead['sample_range'],
                  object_index=lead['object_index'], source_triangle_index=lead['source_triangle_index'])
             for lead in whole.get('continuation', {}).get('attempts', ())
             if lead['state'] == 'seed_crosses_target_plane']
    return dict(first_frame=frame, later_probe=later)


def _cross_plane_basis(forward):
    i = min(range(3), key=lambda axis: abs(forward[axis]))
    unit = tuple(Fraction(axis == i) for axis in range(3))
    tangent = cross(forward, unit)
    tangent = tuple(x / max(map(abs, tangent)) for x in tangent)
    bitangent = cross(forward, tangent)
    bitangent = tuple(x / max(map(abs, bitangent)) for x in bitangent)
    return tangent, bitangent, forward


def _cross_plane_chart_planes(basis):
    tangent, bitangent, forward = basis
    forward_norm = dot(forward, forward)
    planes = [forward]
    for axis in (tangent, bitangent):
        scale = _FOCUS_CROSS_PLANE_SLOPE_LIMIT * dot(axis, axis)
        for sign in (-1, 1):
            plane = tuple(scale * n + sign * forward_norm * u for n, u in zip(forward, axis, strict=True))
            size = max(map(abs, plane))
            planes.append(tuple(q / size for q in plane))
    return tuple(planes)


def _cross_plane_aabb_rejection(bounds, anchor, planes):
    low, high = bounds
    if not all(math.isfinite(q) for q in (*low, *high)):
        return None
    low, high = vector(low), vector(high)
    for i, plane in enumerate(planes):
        upper = sum(q * ((hi if q > 0 else lo) - a)
                    for q, lo, hi, a in zip(plane, low, high, anchor, strict=True))
        if upper < 0:
            return i
    return None


def _cross_plane_negative_vertices(vertices, plane, anchor):
    """Outwardly enclose an exact affine support test on binary64 vertices."""
    try:
        offset = float(-dot(plane, anchor))
    except OverflowError:
        return np.zeros(len(vertices), dtype=bool)
    with np.errstate(over='ignore', under='ignore', invalid='ignore'):
        upper = np.full(len(vertices), np.nextafter(offset, math.inf))
        finite = np.isfinite(upper)
        for coordinates, term in zip(vertices.T, plane, strict=True):
            coefficient = float(term)
            low, high = np.nextafter(coefficient, -math.inf), np.nextafter(coefficient, math.inf)
            piece = np.maximum(coordinates * low, coordinates * high)
            upper += np.nextafter(piece, math.inf)
            finite &= np.isfinite(piece) & np.isfinite(upper)
            upper = np.nextafter(upper, math.inf)
    return finite & (upper < 0)


def _cross_plane_scope(prepared, owners, bounds, basis, anchor, stats, check_budget):
    check_budget('focus_before_occluder_cross_plane_scope')
    started = time.perf_counter_ns()
    planes = _cross_plane_chart_planes(basis)
    scope = dict(schema='strict-anchor-chart-scope-v1', state='checking', input_faces=stats['input_faces'],
                 retained_faces=0, object_rejected_faces=0, partition_rejected_faces=0, object_bounds_checked=0,
                 cheap_face_visits=0, cheap_vertex_visits=0, cheap_face_plane_tests=0, cheap_vertex_plane_tests=0,
                 coarse_face_limit=_FOCUS_PROBE_FACE_LIMIT, coarse_vertex_limit=_FOCUS_PROBE_VERTEX_LIMIT,
                 chart_planes_world_exact=[list(map(str, p)) for p in planes], objects=[])
    stats['geometry_scope'] = scope
    retained = {}
    try:
        _side_channel_check_coordinates(planes)
        if scope['input_faces'] > _FOCUS_PROBE_FACE_LIMIT:
            raise _SideChannelLimit('coarse_face_limit')
        for owner in owners:
            check_budget('focus_occluder_cross_plane_scope_object')
            mesh = prepared.meshes[owner]
            count = len(mesh.faces)
            scope['object_bounds_checked'] += 1
            plane = _cross_plane_aabb_rejection(bounds[owner], anchor, planes)
            detail = dict(object_index=owner, input_faces=count, aabb_plane_index=plane,
                          partition_checked=False, rejected_runs=[], retained_faces=0)
            scope['objects'].append(detail)
            if plane is not None:
                scope['object_rejected_faces'] += count
                continue
            if scope['cheap_vertex_visits'] + len(mesh.vertices) > _FOCUS_PROBE_VERTEX_LIMIT:
                raise _SideChannelLimit('coarse_vertex_limit')
            scope['cheap_vertex_visits'] += len(mesh.vertices)
            scope['cheap_face_visits'] += count
            detail['partition_checked'] = True
            reasons = np.full(count, -1, dtype=np.int8)
            for index, plane in enumerate(planes):
                check_budget('focus_occluder_cross_plane_scope_partition')
                negative = _cross_plane_negative_vertices(mesh.vertices, plane, anchor)
                outside = negative[mesh.faces].all(axis=1)
                reasons[(reasons < 0) & outside] = index
                scope['cheap_face_plane_tests'] += count
                scope['cheap_vertex_plane_tests'] += len(mesh.vertices)
            keep = np.flatnonzero(reasons < 0).tolist()
            changes = np.r_[0, np.flatnonzero(reasons[:-1] != reasons[1:]) + 1, count]
            detail['rejected_runs'] = [[int(start), int(stop), int(reasons[start])]
                                       for start, stop in zip(changes[:-1], changes[1:], strict=True)
                                       if start < stop and reasons[start] >= 0]
            detail['retained_faces'] = len(keep)
            scope['retained_faces'] += len(keep)
            scope['partition_rejected_faces'] += count - len(keep)
            retained[owner] = keep
        scope['state'] = 'within_detailed_limit' if scope['retained_faces'] <= _FOCUS_CROSS_PLANE_FACE_LIMIT else 'face_limit'
        check_budget('focus_after_occluder_cross_plane_scope')
    except _SideChannelLimit as error:
        scope['state'] = str(error)
        raise
    finally:
        scope.update(_interval(started))
    return retained, planes


def _cross_plane_cone(p, q, r):
    p_q = cross(p, q)
    determinant = dot(p_q, r)
    if determinant == 0:
        # A ray not lying in this plane meets it only at the anchor.
        # Keep the original plane for the rounded-ray ambiguity check.
        plane = cross(subtract(q, p), subtract(r, p))
        return (plane,) if any(plane) else ()
    sign = 1 if determinant > 0 else -1
    planes = tuple(tuple(sign * x for x in n) for n in (cross(q, r), cross(r, p), p_q))
    _side_channel_check_coordinates(planes)
    return planes


def _cross_plane_outline(planes, basis, window):
    outline = window
    for plane in planes:
        a, b, c = (dot(axis, plane) for axis in basis)
        outline = _side_channel_clip(outline, tuple(a * x + b * y + c for x, y in outline))
        if not outline:
            break
    return outline


def _cross_plane_shadow(points, anchor, basis, window):
    rays = tuple(subtract(p, anchor) for p in points)
    if max(dot(basis[2], ray) for ray in rays) <= 0:
        return 'behind_anchor', (), ()
    planes = _cross_plane_cone(*rays)
    if len(planes) != 3:
        return 'anchor_plane', (), planes
    outline = _cross_plane_outline(planes, basis, window)
    return 'angular_shadow' if signed_area(outline) > 0 else 'outside_chart', outline, planes


def _tessellation_plane_groups(mesh, rows, stats, check_budget):
    points = {}
    grouped = {}
    for row in rows:
        check_budget('focus_occluder_tessellation_source')
        stats['source_faces_checked'] += 1
        vertices = []
        for index in map(int, mesh.faces[row]):
            if index not in points:
                points[index] = vector(mesh.vertices[index].tolist())
                _side_channel_check_coordinates((points[index],))
            vertices.append(points[index])
        a, b, c = vertices
        normal = cross(subtract(b, a), subtract(c, a))
        pivot = max(range(3), key=lambda i: abs(normal[i]))
        if normal[pivot] == 0:
            continue
        plane = tuple(x / normal[pivot] for x in normal)
        offset = dot(plane, a)
        _side_channel_check_coordinates((plane, (offset,)))
        projected = tuple(tuple(x for i, x in enumerate(p) if i != pivot) for p in vertices)
        if signed_area(projected) < 0:
            projected = projected[::-1]
        grouped.setdefault((plane, offset, pivot), {})[row] = projected
    return grouped


def _tessellation_components(triangles, check_budget):
    # Exact-coordinate incidence permits an evaluated duplicate-index seam.
    incidence = {}
    for row, triangle in triangles.items():
        check_budget('focus_occluder_tessellation_incidence')
        for a, b in _side_channel_sides(triangle):
            edge = tuple(sorted((a, b)))
            sharing = incidence.setdefault(edge, [])
            if len(sharing) >= 2 or sharing and sharing[0][1] == a:
                raise _SideChannelLimit('ambiguous_edge_incidence')
            sharing.append((row, a, b))
    neighbors = {row: [] for row in triangles}
    outer = {}
    for sharing in incidence.values():
        if len(sharing) == 1:
            row, a, b = sharing[0]
            outer.setdefault(row, []).append((a, b))
        else:
            (row, _, _), (other, _, _) = sharing
            neighbors[row].append(other)
            neighbors[other].append(row)
    seen = set()
    for first in triangles:
        if first in seen:
            continue
        component = [first]
        boundary = []
        seen.add(first)
        for row in component:
            check_budget('focus_occluder_tessellation_component')
            boundary.extend(outer.get(row, ()))
            for other in neighbors[row]:
                if other not in seen:
                    component.append(other)
                    seen.add(other)
        yield sorted(component), boundary


def _tessellation_loops(boundary, check_budget):
    following = dict(boundary)
    if len(following) != len(boundary) or set(following.values()) != set(following):
        raise _SideChannelLimit('ambiguous_contour_incidence')
    pending = dict(following)
    loops = []
    while pending:
        start = point = next(iter(pending))
        cycle = []
        while point in pending:
            check_budget('focus_occluder_tessellation_contour')
            cycle.append(point)
            point = pending.pop(point)
        if point != start or len(loops) >= _FOCUS_TESSELLATION_LOOP_LIMIT:
            raise _SideChannelLimit('contour_loop_limit')
        corners = []
        for a, b, c in zip(cycle[-1:] + cycle[:-1], cycle, cycle[1:] + cycle[:1], strict=True):
            turn = _side_channel_turn(a, b, c)
            if turn:
                corners.append(b)
            elif dot(subtract(b, a), subtract(c, b)) <= 0:
                raise _SideChannelLimit('ambiguous_collinear_turn')
        if not 3 <= len(corners) <= _FOCUS_TESSELLATION_CORNER_LIMIT:
            raise _SideChannelLimit('contour_corner_limit')
        orientation = signed_area(corners)
        if not orientation:
            raise _SideChannelLimit('degenerate_contour')
        outline = tuple(corners if orientation > 0 else corners[::-1])
        for a, b in _side_channel_sides(outline):
            check_budget('focus_occluder_tessellation_convexity')
            if any(p not in (a, b) and _side_channel_turn(a, b, p) <= 0 for p in outline):
                raise _SideChannelLimit('nonconvex_contour')
        loops.append((orientation > 0, outline, len(cycle)))
    return loops


def _tessellation_occupied_pieces(component, boundary, triangles, check_budget):
    loops = _tessellation_loops(boundary, check_budget)
    outer = [(polygon, count) for positive, polygon, count in loops if positive]
    if len(outer) != 1:
        raise _SideChannelLimit('ambiguous_outer_contour')
    (outline, _), = outer
    holes = [polygon for positive, polygon, _ in loops if not positive]
    for i, hole in enumerate(holes):
        check_budget('focus_occluder_tessellation_hole')
        if any(_side_channel_turn(a, b, p) <= 0 for a, b in _side_channel_sides(outline) for p in hole):
            raise _SideChannelLimit('hole_touches_outer_contour')
        for other in holes[:i]:
            if not any(all(_side_channel_turn(a, b, p) < 0 for p in y)
                       for x, y in ((hole, other), (other, hole)) for a, b in _side_channel_sides(x)):
                raise _SideChannelLimit('ambiguous_hole_contact')
    area = signed_area(outline) - sum(map(signed_area, holes))
    # Each triangle contributes positive winding. Opposite internal edges cancel,
    # so the certified contours enclose exactly one coverage of outer minus holes.
    if sum(signed_area(triangles[row]) for row in component) != area:
        raise _SideChannelLimit('source_area_mismatch')
    pieces = [outline]
    for hole in holes:
        remaining = []
        for piece in pieces:
            check_budget('focus_occluder_tessellation_subtract_hole')
            remaining.extend(_side_channel_subtract(piece, hole))
            if len(remaining) > _FOCUS_TESSELLATION_PIECE_LIMIT:
                raise _SideChannelLimit('contour_piece_limit')
        pieces = remaining
    if sum(map(signed_area, pieces)) != area:
        raise _SideChannelLimit('analytic_area_mismatch')
    return loops, pieces, area


def _tessellation_original_components(mesh, work, check_budget):
    """Index current source rows linked by an exact evaluated world edge."""
    parents = list(range(len(mesh.faces)))
    weights = [1] * len(parents)
    first_rows = {}
    points = {}

    def root(row):
        while row != parents[row]:
            parents[row] = parents[parents[row]]
            row = parents[row]
        return row

    for row, face in enumerate(mesh.faces):
        check_budget('focus_occluder_tessellation_index_source')
        work['faces_indexed'] += 1
        vertices = []
        for i in map(int, face):
            if i not in points:
                points[i] = tuple(mesh.vertices[i].tolist())
            vertices.append(points[i])
        for a, b in _side_channel_sides(vertices):
            work['edge_visits'] += 1
            if a == b:
                continue
            previous = first_rows.setdefault(tuple(sorted((a, b))), row)
            before, after = root(previous), root(row)
            if before == after:
                continue
            if weights[before] < weights[after]:
                before, after = after, before
            parents[after] = before
            weights[before] += weights[after]
    components = {}
    for row in range(len(parents)):
        check_budget('focus_occluder_tessellation_index_component')
        components.setdefault(root(row), []).append(row)
    return components.values()


def _tessellation_source_scope(prepared, pending, proof, check_budget):
    available = sum(map(len, pending.values()))
    complete = {owner: len(prepared.meshes[owner].faces) for owner in pending}
    if (available <= _FOCUS_TESSELLATION_FACE_LIMIT
            and all(len(rows) == complete[owner] for owner, rows in pending.items())):
        return pending
    check_budget('focus_before_occluder_tessellation_index')
    started = time.perf_counter_ns()
    work = dict(schema='original-contour-source-scope-v1', state='indexed',
                index_face_limit=_FOCUS_TESSELLATION_INDEX_FACE_LIMIT, faces_indexed=0, edge_visits=0,
                objects=[], selected_components=[], components_considered=0, exact_rows_reserved=0)
    proof['original_contour_scope'] = work
    try:
        if sum(complete.values()) > _FOCUS_TESSELLATION_INDEX_FACE_LIMIT:
            work['state'] = 'contour_index_face_limit'
            if available <= _FOCUS_TESSELLATION_FACE_LIMIT:
                work['exact_rows_reserved'] = available
                return pending
            raise _SideChannelLimit('tessellation_face_limit')
        order = []
        for owner, rows in pending.items():
            check_budget('focus_occluder_tessellation_index_owner')
            present = set(rows)
            first = work['faces_indexed']
            components = _tessellation_original_components(prepared.meshes[owner], work, check_budget)
            work['objects'].append(dict(object_index=owner, faces_indexed=work['faces_indexed'] - first,
                                        original_component_count=len(components)))
            for component in components:
                current = [row for row in component if row in present]
                if len(current) >= _FOCUS_TESSELLATION_MIN_FACES:
                    order.append((owner, component, current))
        result = {}
        for owner, component, current in sorted(order, key=lambda item: -len(item[2])):
            check_budget('focus_occluder_tessellation_index_select')
            work['components_considered'] += 1
            remaining = _FOCUS_TESSELLATION_FACE_LIMIT - work['exact_rows_reserved']
            if len(current) > remaining:
                continue
            source = component if len(component) <= remaining else current
            work['exact_rows_reserved'] += len(source)
            result.setdefault(owner, []).extend(source)
            work['selected_components'].append(dict(object_index=owner, source_triangle_indices=source,
                original_component_faces=len(component), retained_faces=len(current),
                mode='original_component' if source is component else 'retained_partial'))
        if not result:
            work['state'] = 'no_component_within_reserve'
            if available > _FOCUS_TESSELLATION_FACE_LIMIT:
                raise _SideChannelLimit('tessellation_face_limit')
        return {owner: sorted(rows) for owner, rows in result.items()}
    finally:
        work.update(_interval(started))


def _cross_plane_tessellation(prepared, retained, input_count, stats, check_budget):
    pending = {owner: rows for owner, rows in retained.items() if len(rows) >= _FOCUS_TESSELLATION_MIN_FACES}
    if input_count < _FOCUS_CROSS_PLANE_FACE_LIMIT or not pending:
        return {}, set()
    check_budget('focus_before_occluder_tessellation')
    started = time.perf_counter_ns()
    proof = dict(schema='exact-planar-contours-v1', state='no_equivalent_contour',
                 source_face_limit=_FOCUS_TESSELLATION_FACE_LIMIT, component_limit=_FOCUS_TESSELLATION_COMPONENT_LIMIT,
                 minimum_component_faces=_FOCUS_TESSELLATION_MIN_FACES, loop_limit=_FOCUS_TESSELLATION_LOOP_LIMIT,
                 corner_limit=_FOCUS_TESSELLATION_CORNER_LIMIT, piece_limit=_FOCUS_TESSELLATION_PIECE_LIMIT,
                 retained_faces_before=input_count, angular_faces_before=input_count,
                 source_faces_checked=0, covered_source_faces=0, retired_source_faces=0, analytic_faces=0,
                 components_checked=0, patches=[], refusals=[], analytic_rows=[])
    stats['tessellation'] = proof
    substitutions = {}
    consumed = set()
    try:
        scoped = _tessellation_source_scope(prepared, pending, proof, check_budget)
        for owner, rows in scoped.items():
            in_chart = set(pending[owner])
            groups = _tessellation_plane_groups(prepared.meshes[owner], rows, proof, check_budget)
            for (plane, offset, pivot), triangles in groups.items():
                if len(triangles) < _FOCUS_TESSELLATION_MIN_FACES:
                    continue
                try:
                    for component, boundary in _tessellation_components(triangles, check_budget):
                        if len(component) < _FOCUS_TESSELLATION_MIN_FACES:
                            continue
                        retired = [row for row in component if row in in_chart]
                        if proof['components_checked'] >= _FOCUS_TESSELLATION_COMPONENT_LIMIT:
                            raise _SideChannelLimit('tessellation_component_limit')
                        proof['components_checked'] += 1
                        try:
                            loops, pieces, area = _tessellation_occupied_pieces(component, boundary, triangles, check_budget)
                        except _SideChannelLimit as error:
                            proof['refusals'].append(dict(object_index=owner, first_source_row=component[0], state=str(error)))
                            continue
                        count = sum(len(piece) - 2 for piece in pieces)
                        if not 0 < count < len(retired) or count > _FOCUS_TESSELLATION_PIECE_LIMIT:
                            continue

                        def restore(point):
                            world = list(point)
                            world.insert(pivot, Fraction(0))
                            world[pivot] = offset - dot(plane, world)
                            return tuple(world)

                        geometry = []
                        for piece in pieces:
                            check_budget('focus_occluder_tessellation_restore')
                            polygon = tuple(map(restore, piece))
                            _side_channel_check_coordinates(polygon)
                            geometry.extend((polygon[0], a, b) for a, b in zip(polygon[1:-1], polygon[2:], strict=True))
                        index = len(proof['patches'])
                        patch = dict(object_index=owner, source_triangle_indices=component,
                            plane_world_exact=list(map(str, plane)), plane_offset_exact=str(offset), projection_drop_axis=pivot,
                            contour_loops=[dict(role='outer' if positive else 'hole', original_edges=edges,
                                corners_world_exact=[list(map(str, restore(p))) for p in outline])
                                for positive, outline, edges in loops],
                            covered_projected_area_exact=str(area), analytic_triangle_count=count)
                        if retired != component:
                            patch['retired_source_triangle_indices'] = retired
                        proof['patches'].append(patch)
                        proof['covered_source_faces'] += len(component)
                        proof['retired_source_faces'] += len(retired)
                        proof['analytic_faces'] += count
                        substitutions[owner, retired[0]] = index, geometry
                        consumed.update((owner, row) for row in retired[1:])
                except _SideChannelLimit as error:
                    if str(error) == 'tessellation_component_limit':
                        raise
                    proof['refusals'].append(dict(object_index=owner, first_source_row=next(iter(triangles)), state=str(error)))
    except _SideChannelLimit as error:
        proof['state'] = str(error)
    else:
        if substitutions:
            proof['state'] = 'equivalent_contours'
    proof['angular_faces_after'] = input_count - proof['retired_source_faces'] + proof['analytic_faces']
    proof.update(_interval(started))
    check_budget('focus_after_occluder_tessellation')
    return substitutions, consumed


def _cross_plane_angular_operands(prepared, retained, substitutions, consumed, check_budget):
    for owner, rows in retained.items():
        mesh = prepared.meshes[owner]
        points = {}
        for row in rows:
            if (owner, row) in consumed:
                continue
            if (owner, row) in substitutions:
                patch, triangles = substitutions[owner, row]
                for index, triangle in enumerate(triangles):
                    check_budget('focus_occluder_cross_plane_source')
                    yield owner, None, (patch, index), triangle
                continue
            check_budget('focus_occluder_cross_plane_source')
            vertices = []
            for vertex in map(int, mesh.faces[row]):
                if vertex not in points:
                    points[vertex] = vector(mesh.vertices[vertex].tolist())
                    _side_channel_check_coordinates((points[vertex],))
                vertices.append(points[vertex])
            yield owner, row, None, tuple(vertices)


def _cross_plane_subtract_shadow(cells, shadow, stats, check_budget, checkpoint):
    xlo, xhi = min(p[0] for p in shadow), max(p[0] for p in shadow)
    ylo, yhi = min(p[1] for p in shadow), max(p[1] for p in shadow)
    pending = []
    for cell in cells:
        check_budget(checkpoint)
        if stats['cell_checks'] >= _FOCUS_CROSS_PLANE_CELL_CHECK_LIMIT:
            raise _SideChannelLimit('cell_check_limit')
        stats['cell_checks'] += 1
        if (max(p[0] for p in cell) < xlo or min(p[0] for p in cell) > xhi
                or max(p[1] for p in cell) < ylo or min(p[1] for p in cell) > yhi):
            pending.append(cell)
        else:
            pending.extend(_side_channel_subtract(cell, shadow))
        if len(pending) > _FOCUS_CROSS_PLANE_CELL_LIMIT:
            raise _SideChannelLimit('cell_limit')
    stats['peak_cells'] = max(stats['peak_cells'], len(pending))
    return pending


def _cross_plane_cells(prepared, mask, bounds, evidence, anchor, basis, stats, check_budget):
    # The witness starts this fallback, but every displayed original triangle
    # can constrain the search, including unselected faces of the target.
    first = [row['object_index'] for row in (*evidence['first_frame'], *evidence['later_probe'])]
    owners = [i for i in dict.fromkeys((*first, *range(len(mask)))) if mask[i]]
    stats['input_faces'] = sum(len(prepared.meshes[i].faces) for i in owners)
    chart_planes = ()
    if stats['input_faces'] > _FOCUS_CROSS_PLANE_FACE_LIMIT:
        retained, chart_planes = _cross_plane_scope(prepared, owners, bounds, basis, anchor, stats, check_budget)
        count = stats['geometry_scope']['retained_faces']
        substitutions, consumed = _cross_plane_tessellation(prepared, retained, count, stats, check_budget)
        if stats.get('tessellation', {}).get('angular_faces_after', count) > _FOCUS_CROSS_PLANE_FACE_LIMIT:
            raise _SideChannelLimit('face_limit')
    else:
        retained = {owner: range(len(prepared.meshes[owner].faces)) for owner in owners}
        substitutions, consumed = {}, set()
    extent = Fraction(_FOCUS_CROSS_PLANE_SLOPE_LIMIT)
    window = ((-extent, -extent), (extent, -extent), (extent, extent), (-extent, extent))
    cells = [window]
    camera_planes = []
    for owner, source, analytic, points in _cross_plane_angular_operands(
            prepared, retained, substitutions, consumed, check_budget):
        stats['faces_scanned'] += 1
        state, shadow, planes = _cross_plane_shadow(points, anchor, basis, window)
        if analytic is not None:
            stats['tessellation']['analytic_rows'].append([owner, *analytic, state])
        else:
            stats['source_rows'].append([owner, source, state])
        if planes:
            camera_planes.append(planes)
        if state != 'angular_shadow':
            continue
        stats['shadow_faces'] += 1
        cells = _cross_plane_subtract_shadow(cells, shadow, stats, check_budget, 'focus_occluder_cross_plane_cell')
        if not cells:
            return (), camera_planes, chart_planes
    return sorted(cells, key=signed_area, reverse=True), camera_planes, chart_planes


def _cross_plane_camera_clear(ray, camera_planes, stats, check_budget):
    # The rounded camera must strictly miss all original triangle cones.
    # Their finite-window clip points are never reported as mesh edges.
    for planes in camera_planes:
        check_budget('focus_occluder_cross_plane_camera')
        stats['camera_shadow_checks'] += 1
        values = [dot(plane, ray) for plane in planes]
        guards = [sum(map(abs, plane)) / (1 << 36) for plane in planes]
        if len(planes) == 1:
            if abs(values[0]) <= guards[0]:
                return False
        elif all(value >= -guard for value, guard in zip(values, guards, strict=True)):
            return False
    return True


def _cross_plane_complement_charts(basis):
    u, v, forward = basis
    margin = Fraction(1, _FOCUS_CROSS_PLANE_SLOPE_LIMIT)
    side = ((-1, -1), (1, -1), (1, margin), (-1, margin))
    back = ((-1, -1), (1, -1), (1, 1), (-1, 1))
    # Each ray is represented where one coefficient of the same orthogonal
    # basis dominates. The four side charts include the grazing band and
    # the remaining rear directions are represented in the back chart.
    for axis, other in ((u, v), (v, u)):
        for sign in (1, -1):
            yield (other, forward, tuple(sign * q for q in axis)), side
    yield (u, v, tuple(-q for q in forward)), back


def _cross_plane_complement_cells(cones, basis, window, stats, check_budget):
    cells = [window]
    for planes in cones:
        if len(planes) != 3:
            continue
        check_budget('focus_reachable_chart_shadow')
        shadow = _cross_plane_outline(planes, basis, window)
        if signed_area(shadow) <= 0:
            continue
        cells = _cross_plane_subtract_shadow(cells, shadow, stats, check_budget, 'focus_reachable_chart_cell')
        if not cells:
            break
    return cells


def _cross_plane_anchor_order(polygon, spans):
    x, y = (sum(axis) / len(polygon) - Fraction(1, 2) for axis in zip(*polygon, strict=True))
    closest = round(x)
    pending = []

    def put(row, col, stop, step):
        distance = (float(col - x) ** 2 + float(row - y) ** 2)
        heappush(pending, (distance, row, col, stop, step))

    for row, lo, hi in spans:
        first = max(lo, min(hi, closest))
        put(row, first, hi, 1)
        if lo < first:
            put(row, first - 1, lo, -1)
    result = []
    while pending and len(result) < _FOCUS_LOCALIZED_SAMPLE_LIMIT:
        _, row, col, stop, step = heappop(pending)
        result.append((row, col))
        if col != stop:
            put(row, col + step, stop, step)
    return result


def _cross_plane_complement_trials(prepared, mask, bounds, existing, anchor, basis, primary, check_budget):
    check_budget('focus_before_reachable_view_charts')
    started = time.perf_counter_ns()
    stats = dict(schema='reachable-view-charts-v1', state='no_open_cell',
                 initial_faces=primary['faces_scanned'], faces_scanned=0, source_rows=[],
                 face_limit=_FOCUS_CROSS_PLANE_FACE_LIMIT, cell_limit=_FOCUS_CROSS_PLANE_CELL_LIMIT,
                 initial_cell_checks=primary['cell_checks'], cell_checks=primary['cell_checks'],
                 cell_check_limit=_FOCUS_CROSS_PLANE_CELL_CHECK_LIMIT, peak_cells=1,
                 view_limit=_FOCUS_CROSS_PLANE_VIEW_LIMIT, camera_shadow_checks=0, charts=[], candidates={},
                 scanlines_checked=primary['scanlines_checked'], edge_local_samples=0)
    primary['chart_extension'] = stats
    trials = []
    try:
        if (stats['initial_faces'] + sum(len(mesh.faces) for mesh, active in zip(
                prepared.meshes, mask, strict=True) if active) > _FOCUS_CROSS_PLANE_FACE_LIMIT):
            raise _SideChannelLimit('face_limit')
        cones = []
        for owner, (mesh, active) in enumerate(zip(prepared.meshes, mask, strict=True)):
            if not active:
                continue
            for row, face in enumerate(mesh.faces):
                check_budget('focus_reachable_chart_source')
                rays = tuple(subtract(vector(mesh.vertices[int(i)].tolist()), anchor) for i in face)
                _side_channel_check_coordinates(rays)
                planes = _cross_plane_cone(*rays)
                stats['faces_scanned'] += 1
                stats['source_rows'].append([owner, row, len(planes)])
                if planes:
                    cones.append(planes)
        cells = []
        for chart, (axes, window) in enumerate(_cross_plane_complement_charts(basis)):
            detail = dict(basis_world_exact=[list(map(str, row)) for row in axes],
                          window_xy_exact=[list(map(str, row)) for row in window],
                          initial_cell_checks=stats['cell_checks'], completed=False)
            stats['charts'].append(detail)
            try:
                open_cells = _cross_plane_complement_cells(cones, axes, window, stats, check_budget)
            except _SideChannelLimit as error:
                detail.update(state=str(error), closed_cell_checks=stats['cell_checks'])
                stats['state'] = str(error)
                if str(error) == 'cell_check_limit':
                    break
                continue
            detail.update(completed=True, final_cells=len(open_cells), closed_cell_checks=stats['cell_checks'])
            cells.extend((chart, axes, cell) for cell in open_cells)
        if cells:
            stats['state'] = 'no_supported_camera'
        # Propose cameras from the largest complete cells. We prove the
        # rounded physical ray again before giving its pixels to the sampler.
        ranked = sorted(cells, key=lambda item: signed_area(item[2]), reverse=True)
        for chart, axes, cell in ranked[:_FOCUS_CROSS_PLANE_VIEW_LIMIT]:
            x, y = (Fraction(math.fsum(map(float, axis)) / len(cell)) for axis in zip(*cell, strict=True))
            if any(_side_channel_turn(a, b, (x, y)) <= 0 for a, b in _side_channel_sides(cell)):
                continue
            direction = tuple(n + x * u + y * v for u, v, n in zip(*axes, strict=True))
            _side_channel_check_coordinates((direction,))
            name = f'OCCLUDER_REACHABLE_{len(stats["candidates"])}'
            scale = max(map(abs, direction))
            camera, = _observation_target_cameras(prepared.region_mesh.vertices.tolist(), bounds,
                                                  directions=[(name, [float(q / scale) for q in direction])])['views']
            ray = vector(camera['target_to_eye_unit'])
            record = dict(pose=camera, chart=chart, cell_xy_exact=[list(map(str, p)) for p in cell],
                          slopes_exact=[str(x), str(y)], ray_world_exact=list(map(str, direction)),
                          state='camera_clearance_uncertain', hits=0, samples=[], eligible_pixel_centres=0)
            stats['candidates'][name] = record
            if (not _cross_plane_camera_clear(ray, cones, stats, check_budget)
                    or any(math.dist(camera['target_to_eye_unit'], old) <= 1e-12 for old in existing)):
                continue
            target = _occluder_target_projection(prepared, camera)
            scanlines_before = stats['scanlines_checked']
            bounded = None
            if target and not trials:
                available_rows = _FOCUS_LOCALIZED_SCANLINE_LIMIT - scanlines_before
                if 0 < available_rows < len(_localized_pixel_rows(target[0], camera['size_px'][0])):
                    remaining = _FOCUS_LOCALIZED_SAMPLE_LIMIT - primary['previous_local_samples']
                    if remaining >= _MIN_SURFACE_PIXELS:
                        bounded = dict(target_centres=remaining)
                        record['bounded_scanlines'] = bounded
            try:
                if bounded is not None:
                    spans = _localized_pixel_spans(target[0], camera['size_px'][0], stats, check_budget, bounded=bounded)
                else:
                    spans = _localized_pixel_spans(target[0], camera['size_px'][0], stats, check_budget) if target else []
            except _LocalizedScanlineLimit as error:
                # No spans from this camera have returned. Keep the complete
                # trials and let the normal shared-budget sampler verify them.
                record['state'] = stats['state'] = str(error)
                stats['preparation_stop'] = dict(reason=str(error), candidate=name, scanlines_before=scanlines_before,
                    scanlines_checked=stats['scanlines_checked'], scanline_limit=_FOCUS_LOCALIZED_SCANLINE_LIMIT,
                    retained_candidates=[trial.camera['name'] for trial in trials])
                break
            count = sum(hi - lo + 1 for _, lo, hi in spans)
            record.update(state='insufficient_target_footprint', eligible_pixel_centres=count)
            if count >= _MIN_SURFACE_PIXELS:
                existing.append(camera['target_to_eye_unit'])
                record['state'] = 'ready'
                trials.append(_ForegroundTrial(
                    camera, target[0], spans, record, _cross_plane_anchor_order(target[0], spans)))
            if bounded is not None:
                if not trials:
                    record['state'] = 'insufficient_bounded_centres'
                    stats['state'] = bounded['state']
                break
    except (ArithmeticError, BlenderHostError, _SideChannelLimit) as error:
        stats['state'] = str(error)
        trials.clear()
    stats['proposal_ns'] = time.perf_counter_ns() - started
    return trials, stats, started


def _focus_occluder_cross_plane(prepared, mask, bounds, poses, forward, targets, whole, samples_used, check_budget):
    evidence = _cross_plane_evidence(whole)
    if (not any(evidence.values())
            and any(p['state'] in ('mesh_face_limit', 'component_face_limit', 'support_limit', 'row_limit')
                    for p in (*whole['components'], *whole.get('patch_fallback', {}).get('components', ())))
            and sum(len(mesh.faces) for mesh, visible in zip(prepared.meshes, mask, strict=True) if visible)
            > _FOCUS_CROSS_PLANE_FACE_LIMIT):
        # The old connected-component proof can itself run out of budget
        # before reaching the angular limit on one joined displayed mesh.
        # Only real first-frame depth witnesses can seed a scoped attempt.
        seen = set()
        for i, point in enumerate(whole['frame_points']):
            if point['state'] != 'verified_foreground':
                continue
            owner, row = point['owner_object_index'], point['owner_source_triangle_index']
            if (owner, row) not in seen:
                seen.add((owner, row))
                evidence['first_frame'].append(dict(object_index=owner, source_triangle_index=row, frame_point_index=i))
    if not any(evidence.values()):
        return None
    check_budget('focus_before_occluder_cross_plane')
    started = time.perf_counter_ns()
    stats = dict(schema='observed-cross-plane-angular-v1', evidence=evidence, state='no_open_cell',
                 face_limit=_FOCUS_CROSS_PLANE_FACE_LIMIT, cell_check_limit=_FOCUS_CROSS_PLANE_CELL_CHECK_LIMIT,
                 cell_limit=_FOCUS_CROSS_PLANE_CELL_LIMIT, view_limit=_FOCUS_CROSS_PLANE_VIEW_LIMIT,
                 slope_limit=_FOCUS_CROSS_PLANE_SLOPE_LIMIT, faces_scanned=0, shadow_faces=0, cell_checks=0,
                 peak_cells=1, final_cells=0, camera_shadow_checks=0, source_rows=[], candidates={},
                 previous_local_samples=samples_used, edge_local_samples=0,
                 scanlines_checked=whole['scanlines_checked'])
    whole['cross_plane'] = stats
    trials = []
    try:
        basis = _cross_plane_basis(forward)
        anchor = tuple(sum(axis) / len(targets) for axis in zip(*targets, strict=True))
        stats.update(anchor_world_exact=list(map(str, anchor)),
                     chart_basis_world_exact=[list(map(str, axis)) for axis in basis])
        cells, camera_planes, chart_planes = _cross_plane_cells(
            prepared, mask, bounds, evidence, anchor, basis, stats, check_budget)
        stats['final_cells'] = len(cells)
        existing = [*(pose['target_to_eye_unit'] for pose in poses),
                    *(record['pose']['target_to_eye_unit'] for branch in
                      (whole, whole.get('patch_fallback', {}), whole.get('continuation', {}))
                      for record in branch.get('candidates', {}).values())]
        for i, cell in enumerate(cells[:_FOCUS_CROSS_PLANE_VIEW_LIMIT]):
            # Avoid large common denominators when combining independent
            # exact line intersections. Certify the rounded mean in the cell.
            x, y = (Fraction(math.fsum(map(float, axis)) / len(cell)) for axis in zip(*cell, strict=True))
            if any(_side_channel_turn(a, b, (x, y)) <= 0 for a, b in _side_channel_sides(cell)):
                continue
            direction = tuple(n + x * u + y * v for u, v, n in zip(*basis, strict=True))
            _side_channel_check_coordinates((direction,))
            name = f'OCCLUDER_CROSS_PLANE_{i}'
            scale = max(map(abs, direction))
            camera, = _observation_target_cameras(prepared.region_mesh.vertices.tolist(), bounds,
                                                  directions=[(name, [float(q / scale) for q in direction])])['views']
            ray = vector(camera['target_to_eye_unit'])
            record = dict(pose=camera, cell_xy_exact=[list(map(str, p)) for p in cell],
                          slopes_exact=[str(x), str(y)], ray_world_exact=list(map(str, direction)),
                          state='camera_clearance_uncertain', hits=0, samples=[], eligible_pixel_centres=0)
            stats['candidates'][name] = record
            if (dot(ray, forward) <= Fraction(1e-8)
                    or any(dot(plane, ray) <= sum(map(abs, plane)) / (1 << 36) for plane in chart_planes)
                    or not _cross_plane_camera_clear(ray, camera_planes, stats, check_budget)
                    or any(math.dist(camera['target_to_eye_unit'], old) <= 1e-12 for old in existing)):
                continue
            target = _occluder_target_projection(prepared, camera)
            spans = _localized_pixel_spans(target[0], camera['size_px'][0], stats, check_budget) if target else []
            count = sum(hi - lo + 1 for _, lo, hi in spans)
            record.update(state='insufficient_target_footprint', eligible_pixel_centres=count)
            if count >= _MIN_SURFACE_PIXELS:
                existing.append(camera['target_to_eye_unit'])
                record['state'] = 'ready'
                trials.append(_ForegroundTrial(camera, target[0], spans, record,
                                               _localized_pixel_order(spans, _FOCUS_LOCALIZED_SAMPLE_LIMIT)))
    except (ArithmeticError, BlenderHostError, _SideChannelLimit) as error:
        stats['state'] = str(error)
        trials.clear()
    stats['proposal_ns'] = time.perf_counter_ns() - started
    alternative = _probe_occluder_trials(prepared, mask, trials, samples_used, stats, check_budget)
    if stats['state'] == 'no_open_cell' and not stats['final_cells']:
        more, extension, extension_started = _cross_plane_complement_trials(
            prepared, mask, bounds, existing, anchor, basis, stats, check_budget)
        alternative = _probe_occluder_trials(prepared, mask, more, samples_used, extension, check_budget)
        extension.update(_interval(extension_started))
        stats['scanlines_checked'] = extension['scanlines_checked']
        stats['edge_local_samples'] += extension['edge_local_samples']
        if alternative is not None:
            stats.update(state='matched', selected_candidate=extension['selected_candidate'])
    whole['scanlines_checked'] = stats['scanlines_checked']
    whole['edge_local_samples'] += stats['edge_local_samples']
    stats.update(_interval(started))
    return alternative


def _probe_occluder_rays(prepared, normal, mask, bounds, poses, forward, proposals, samples_used, stats, started,
                         check_budget, *, limit, prefix='OCCLUDER_EDGE'):
    checks = {}
    directions = []
    existing = [np.asarray(pose['target_to_eye_unit']) for pose in poses]
    for _, ray, outward, height, clearance, detail, index in sorted(proposals, key=lambda row: -row[0]):
        unit = np.asarray(ray) / math.hypot(*ray)
        if np.dot(unit, normal) <= 1e-8 or any(np.linalg.norm(unit - old) <= 1e-12 for old in existing):
            continue
        name = f'{prefix}_{len(directions)}'
        directions.append((name, ray))
        existing.append(unit)
        checks[name] = (outward, height, clearance, detail, index)
        if len(directions) == limit:
            break
    stats['nominated_directions'] = len(directions)
    trials = []
    if directions:
        stats['state'] = 'no_supported_camera'
        try:
            cameras = _observation_target_cameras(prepared.region_mesh.vertices.tolist(), bounds, directions=directions)['views']
        except BlenderHostError:
            cameras = ()
        for camera in cameras:
            check_budget('focus_occluder_camera_check')
            name = camera['name']
            outward, height, clearance, detail, index = checks[name]
            ray = vector(camera['target_to_eye_unit'])
            inward = dot(ray, forward)
            if inward <= 0 or height * dot(ray, outward) <= clearance * inward:
                continue
            try:
                target = _occluder_target_projection(prepared, camera)
                spans = _localized_pixel_spans(target[0], camera['size_px'][0], stats, check_budget) if target else []
            except (ArithmeticError, _SideChannelLimit):
                continue
            count = sum(hi - lo + 1 for _, lo, hi in spans)
            record = dict(pose=camera, hits=0, samples=[], state='ready', eligible_pixel_centres=count,
                          component_index=index, **detail)
            stats['candidates'][name] = record
            if count >= _MIN_SURFACE_PIXELS:
                trials.append(_ForegroundTrial(camera, target[0], spans, record,
                                              _localized_pixel_order(spans, _FOCUS_LOCALIZED_SAMPLE_LIMIT)))
    stats['proposal_ns'] = time.perf_counter_ns() - started
    return _probe_occluder_trials(prepared, mask, trials, samples_used, stats, check_budget)


def _probe_occluder_trials(prepared, mask, trials, samples_used, stats, check_budget):
    if trials:
        localized = dict(state='insufficient', samples_checked=samples_used, sample_ns=0, selected_candidate=None)
        _probe_foreground_feedback(prepared, mask, trials, localized, check_budget)
        stats['foreground_feedback'] = localized['foreground_feedback']
        stats['edge_local_samples'] = localized['samples_checked'] - samples_used
        chosen = localized['selected_candidate']
        stats['state'] = 'matched' if chosen else 'insufficient'
        stats['selected_candidate'] = chosen
        if chosen:
            return stats['candidates'][chosen]['pose']
    return None


def _focus_second_view(prepared, normal, display, work, stages, check_budget, *, reference_index, scene_frame=None):
    started = time.perf_counter_ns()
    check_budget('focus_before_side_probe')
    scene = prepared.cameras['views'][0]
    baseline = prepared.cameras['views'][-1]
    retry_normal = baseline['name'] == 'FOCUS'
    mask = tuple(display['participation_mask'])
    face_count = sum(len(mesh.faces) for mesh, visible in zip(prepared.meshes, mask, strict=True) if visible)
    vertex_count = sum(len(mesh.vertices) for mesh in prepared.meshes)
    poses = [dict(baseline, name='NORMAL')]
    votes = {}
    chosen = 'NORMAL'
    alternative = None
    baseline_votes = 0
    tilt_votes = {}
    tilt_elapsed = 0
    tilt_state = 'not_attempted'
    aperture = dict(state='not_attempted', scanned_faces=0, boundary_edges=0, loops=0,
                    proposed_directions=0, probe_views=0, probe_samples=0, proposal_ns=0,
                    probe_ns=0, candidates={})
    thick = dict(state='not_attempted', scanned_faces=0, scanned_edges=0, crease_edges=0, rims=0,
                 mouth_pairs=0, compatible_pairs=0, proposed_directions=0, probe_views=0, probe_samples=0,
                 proposal_ns=0, probe_ns=0, candidates={})
    throat = dict(state='not_attempted', channels=0, scanned_faces=0, section_planes=0, compatible_channels=0,
                  proposed_directions=0, probe_views=0, probe_samples=0, proposal_ns=0, probe_ns=0,
                  paths=[], candidates={})
    side_channel = None
    rectangular_channel = None
    proposal_scope = None
    edge_scope = None

    def probe(views):
        _, counts = select_sparse_attention_view(prepared.meshes, views, object_mask=mask,
            object_index=prepared.object_index, source_triangle_indices=prepared.source_triangle_indices,
            check_budget=check_budget)
        return counts

    if face_count > _FOCUS_PROBE_FACE_LIMIT or vertex_count > _FOCUS_PROBE_VERTEX_LIMIT:
        reason = 'probe_geometry_limit'
    else:
        directions = _focus_side_directions(normal, scene['target_to_eye_unit'])
        bounds = [[mesh.vertices.min(axis=0).tolist(), mesh.vertices.max(axis=0).tolist()]
                  for mesh in prepared.meshes]
        try:
            sides = _observation_target_cameras(prepared.region_mesh.vertices.tolist(), bounds,
                                                directions=directions)
        except BlenderHostError:
            reason = 'probe_camera_unavailable'
        else:
            poses.extend(sides['views'])
            votes = probe(poses)
            baseline_votes = len(votes)
            if len(votes) == len(poses) and not any(votes.values()):
                # Bisect the 0–45 and 45–90 intervals once. The 16-pose
                # fallback uses the same display mask and no additional raster.
                tilt_started = time.perf_counter_ns()
                check_budget('focus_before_tilt_probe')
                tilt_directions = [
                    candidate
                    for angle, label in _FOCUS_TILT_LAYERS
                    for candidate in _focus_side_directions(normal, scene['target_to_eye_unit'],
                        prefix=label, tangent_scale=math.tan(math.radians(angle)))
                ]
                try:
                    tilted = _observation_target_cameras(prepared.region_mesh.vertices.tolist(), bounds,
                                                         directions=tilt_directions)['views']
                except BlenderHostError:
                    tilt_state = 'camera_unavailable'
                else:
                    tilt_votes = probe(tilted)
                    poses.extend(tilted)
                    votes.update(tilt_votes)
                    tilt_state = 'sampled' if len(tilt_votes) == len(tilted) else 'probe_incomplete'
                tilt_elapsed = time.perf_counter_ns() - tilt_started
                if tilt_state == 'sampled' and not any(votes.values()):
                    proposal_started = time.perf_counter_ns()
                    check_budget('focus_before_aperture_proposal')
                    proposal_mask, proposal_face_count = mask, face_count
                    if face_count > _FOCUS_APERTURE_FACE_LIMIT:
                        proposal_mask, proposal_scope = _focus_proposal_scope(
                            prepared, normal, mask, bounds, face_count, reference_index, check_budget)
                        proposal_face_count = proposal_scope['proposal_face_count']
                        work.update(focus_proposal_scope_input_faces=face_count,
                                    focus_proposal_scope_eligible_faces=proposal_face_count)
                    apertures = _focus_aperture_directions(prepared, normal, proposal_mask, poses, proposal_face_count,
                                                         aperture, check_budget)
                    aperture['proposal_ns'] = time.perf_counter_ns() - proposal_started
                    aperture['proposed_directions'] = len(apertures)
                    check_budget('focus_after_aperture_proposal')
                    if apertures:
                        probe_started = time.perf_counter_ns()
                        try:
                            aperture_poses = _observation_target_cameras(
                                prepared.region_mesh.vertices.tolist(), bounds, directions=apertures)['views']
                        except BlenderHostError:
                            aperture['state'] = 'camera_unavailable'
                        else:
                            aperture_votes = probe(aperture_poses)
                            aperture['probe_views'] = len(aperture_votes)
                            aperture['probe_samples'] = len(aperture_votes) * _SPARSE_GRID_SIZE ** 2
                            aperture['state'] = ('sampled' if len(aperture_votes) == len(aperture_poses)
                                                 else 'probe_incomplete')
                            poses.extend(aperture_poses)
                            votes.update(aperture_votes)
                        aperture['probe_ns'] = time.perf_counter_ns() - probe_started
                    if aperture['state'] in ('sampled', 'no_supported_opening') and not any(votes.values()):
                        channels = []
                        votes.update(_probe_thick_aperture(prepared, normal, proposal_mask, poses, proposal_face_count,
                                                          bounds, thick, probe, check_budget, channels=channels))
                        if thick['state'] == 'sampled' and not any(votes.values()):
                            side_inputs = []
                            rectangular_inputs = []
                            votes.update(_probe_channel_throat(prepared, normal, poses, bounds, channels,
                                                               throat, probe, check_budget, side_inputs,
                                                               rectangular_inputs))
                            remaining = _FOCUS_APERTURE_VIEW_LIMIT - throat['probe_views']
                            if (side_inputs and remaining > 0 and not any(votes.values())
                                    and throat['state'] in ('sampled', 'no_shared_projection')):
                                side_votes, side_channel = _probe_side_channel(
                                    prepared, normal, poses, bounds, side_inputs, throat['paths'],
                                    remaining, probe, check_budget)
                                votes.update(side_votes)
                                remaining -= side_channel['probe_views']
                            if (rectangular_inputs and remaining > 0 and not any(votes.values())
                                    and throat['state'] in ('sampled', 'no_shared_projection', 'no_supported_sections')
                                    and (side_channel is None or side_channel['state'] in
                                         ('sampled', 'no_open_block', 'no_supported_direction'))):
                                rectangle_votes, rectangular_channel = _probe_rectangular_channel(
                                    prepared, normal, poses, bounds, rectangular_inputs, throat['paths'],
                                    remaining, probe, mask, check_budget)
                                votes.update(rectangle_votes)
            elif any(votes.values()):
                tilt_state = 'baseline_supported'
            else:
                tilt_state = 'baseline_incomplete'
            local = (rectangular_channel or {}).get('localized_probe', {})
            local_choice = local.get('selected_candidate')
            samples_used = local.get('samples_checked', 0)
            edge_pose = None
            if (local_choice is None and not any(votes.values()) and tilt_state == 'sampled'
                    and scene_frame is not None and _FOCUS_LOCALIZED_SAMPLE_LIMIT - samples_used >= _MIN_SURFACE_PIXELS):
                edge_pose, edge_scope = _focus_occluder_edge_view(
                    prepared, normal, mask, bounds, poses, scene_frame, samples_used, work, check_budget)
            if edge_pose is not None:
                chosen = edge_pose['name']
                poses.append(edge_pose)
            elif local_choice is not None:
                chosen = local_choice
            elif 'NORMAL' in votes:
                chosen = max(votes, key=votes.get)
            if chosen != 'NORMAL':
                alternative = next(pose for pose in poses if pose['name'] == chosen)
                if edge_pose is not None:
                    reason = 'occluder_edge_view_ahead'
                elif local_choice is not None:
                    reason = 'rectangular_channel_localized_probe_ahead'
                elif chosen.startswith('RECTANGULAR_CHANNEL_'):
                    reason = 'rectangular_channel_probe_ahead'
                elif chosen.startswith('SIDE_CHANNEL_'):
                    reason = 'side_channel_probe_ahead'
                elif chosen.startswith('CHANNEL_THROAT_'):
                    reason = 'channel_throat_probe_ahead'
                elif chosen.startswith('THICK_APERTURE_'):
                    reason = 'thick_aperture_probe_ahead'
                else:
                    reason = 'aperture_probe_ahead' if chosen.startswith('APERTURE_') else 'side_probe_ahead'
            else:
                reason = 'normal_kept' if 'NORMAL' in votes else 'normal_probe_unavailable'
    check_budget('focus_after_side_probe')
    samples_per_view = _SPARSE_GRID_SIZE ** 2
    work.update(focus_view_probe_views=len(votes), focus_view_probe_samples=len(votes) * samples_per_view,
                focus_tilt_probe_views=len(tilt_votes), focus_tilt_probe_samples=len(tilt_votes) * samples_per_view,
                focus_aperture_probe_views=aperture['probe_views'], focus_aperture_probe_samples=aperture['probe_samples'],
                focus_thick_aperture_probe_views=thick['probe_views'],
                focus_thick_aperture_probe_samples=thick['probe_samples'],
                focus_channel_throat_probe_views=throat['probe_views'],
                focus_channel_throat_probe_samples=throat['probe_samples'])
    stages['focus_view_direction_selection'] = {
        **_interval(started), 'votes': votes, 'grid_size': _SPARSE_GRID_SIZE,
        'directions_world': {pose['name']: pose['target_to_eye_unit'] for pose in poses},
        'chosen_candidate': chosen, 'reason': reason, 'normal_already_sampled': not retry_normal,
        'displayed_face_count': face_count, 'all_vertex_count': vertex_count,
        'vote_semantics': 'predicted_target_owned_sample_centres',
        'tilt': {'baseline_views': baseline_votes, 'baseline_samples': baseline_votes * samples_per_view,
                 'fallback_views': len(tilt_votes), 'fallback_samples': len(tilt_votes) * samples_per_view,
                 'fallback_state': tilt_state, 'inclinations_deg': [angle for angle, _ in _FOCUS_TILT_LAYERS],
                 'elapsed_ns': tilt_elapsed},
        'aperture': aperture,
        'thick_aperture': thick,
        'channel_throat': throat,
    }
    if side_channel is not None:
        stages['focus_view_direction_selection']['side_channel'] = side_channel
        work.update(focus_side_channel_probe_views=side_channel['probe_views'],
                    focus_side_channel_probe_samples=side_channel['probe_samples'])
    if rectangular_channel is not None:
        stages['focus_view_direction_selection']['rectangular_channel'] = rectangular_channel
        work.update(focus_rectangular_channel_probe_views=rectangular_channel['probe_views'],
                    focus_rectangular_channel_probe_samples=rectangular_channel['probe_samples'])
        localized = rectangular_channel.get('localized_probe')
        if localized is not None:
            work.update(focus_localized_probe_samples=localized['samples_checked'],
                        focus_localized_probe_hits=sum(row['hits'] for row in localized['candidates'].values()),
                        focus_total_probe_samples=work['focus_view_probe_samples'] + localized['samples_checked'])
            foreground = localized.get('foreground_feedback')
            if foreground is not None:
                work.update(focus_foreground_feedback_samples=foreground['feedback_samples'],
                            focus_foreground_feedback_faces=foreground['faces_checked'],
                            focus_foreground_feedback_span_checks=foreground['span_checks'])
    if edge_scope is not None:
        work['focus_total_probe_samples'] = (work['focus_view_probe_samples']
                                             + edge_scope['previous_local_samples'] + edge_scope['edge_local_samples'])
    return alternative, retry_normal, proposal_scope, edge_scope


_LOCATOR_SCHEMA = 'active-observation-focus-locator-v1'
_LOCATOR_LABEL = 'Visible source triangle locator (highlighted pixels)'
_LOCATOR_SCOPE = 'one_visible_current_evaluated_source_triangle'


def _focus_locator_source(frame, owner, triangle):
    fields = ('frame_identity', 'image_ref', 'image_sha256', 'arrays_sha256',
              'owner_mapping_identity', 'host_binding_sha256')
    return {**{'source_' + key: frame[key] for key in fields},
            'object_index': owner, 'source_triangle_index': triangle}


def _focus_locator_identity(source, mask_sha, image_sha, count, contrast):
    return fingerprint((_LOCATOR_SCHEMA, source, mask_sha, image_sha, count, contrast))


def _focus_locator_path(frame):
    original = Path(frame['image_path'])
    return original.with_name(original.stem + '-focus-locator.png')


def focus_locator_array_signature(path):
    stat = path.stat()
    return [stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns]


def _create_focus_locator(frame, buffers, owner, triangle, offset, count, work, stages, check_budget):
    check_budget('focus_locator_before_mask')
    started = time.perf_counter_ns()
    metrics = dict(state='source_pixels_unavailable', minimum_surface_pixels=_MIN_SURFACE_PIXELS,
                   minimum_boundary_pixels=_MIN_BOUNDARY_PIXELS, minimum_rgb_boundary_contrast=_MIN_RGB_CONTRAST)
    stages['focus_locator'] = metrics
    work.update(focus_locator_array_reads=0, focus_locator_array_decodes=0, focus_locator_buffer_reuses=1,
                focus_locator_array_stat_checks=0,
                focus_locator_PNG_encodes=0, focus_locator_PNG_bytes=0, focus_locator_images_published=0)
    try:
        depth = buffers['depth']
        mask = ((buffers['owners'] == owner) & (buffers['triangle_ids'] == offset + triangle)
                & np.isfinite(depth) & (depth > 0))
        actual = int(np.count_nonzero(mask))
        metrics['visible_source_pixels'] = actual
        if actual != count or actual < _MIN_SURFACE_PIXELS:
            return None
        color = buffers['color']
        contrast = int(np.count_nonzero(mask & _contrasting_boundaries(color, mask)))
        metrics['contrasting_boundary_pixels'] = contrast
        if contrast >= _MIN_BOUNDARY_PIXELS:
            metrics['state'] = 'original_boundary_contrast_sufficient'
            return None
        work['focus_locator_array_stat_checks'] = 1
        array_signature = focus_locator_array_signature(Path(frame['arrays_path']))
        if array_signature[2] != frame['compressed_array_file_bytes']:
            metrics['state'] = 'source_array_changed'
            return None
        check_budget('focus_locator_before_encode')
        marked = color.copy()
        # Preserve the whole frame outside the exact source mask. Across the
        # two marker colors, the original red channel changes by at least 128.
        marked[mask] = np.where((color[..., 0][mask] < 128)[:, None], (255, 0, 255), (0, 255, 255))
        encode_started = time.perf_counter_ns()
        with BytesIO() as output:
            Image.fromarray(marked, mode='RGB').save(output, format='PNG')
            png = output.getvalue()
        work.update(focus_locator_PNG_encodes=1, focus_locator_PNG_bytes=len(png))
        metrics['encode_ns'] = time.perf_counter_ns() - encode_started
        image_sha = hashlib.sha256(png).hexdigest()
        mask_sha = hashlib.sha256(mask.tobytes(order='C')).hexdigest()
        source = _focus_locator_source(frame, owner, triangle)
        locator = dict(schema=_LOCATOR_SCHEMA, label=_LOCATOR_LABEL, scope=_LOCATOR_SCOPE,
                       locator_identity=_focus_locator_identity(source, mask_sha, image_sha, actual, contrast),
                       image_path=str(_focus_locator_path(frame)), image_sha256=image_sha, PNG_bytes=len(png),
                       visible_source_pixels=actual, contrasting_boundary_pixels=contrast, mask_sha256=mask_sha,
                       _source_array_signature=array_signature, **source)
        check_budget('focus_locator_before_publish')
        publish_started = time.perf_counter_ns()
        with Path(locator['image_path']).open('xb') as output:
            output.write(png)
        metrics.update(state='published', publish_ns=time.perf_counter_ns() - publish_started)
        work['focus_locator_images_published'] = 1
        return locator
    except OSError:
        metrics['state'] = 'publication_unavailable'
        return None
    finally:
        metrics.update(_interval(started))


@dataclass
class FocusState:
    source_ref: dict | None
    directions: list
    centroid: list | None = None
    normal: list | None = None
    attempted: dict = field(default_factory=dict)
    verified: list = field(default_factory=list)
    best_frame: dict | None = None
    best_sample: dict | None = None
    task_region: dict | None = None
    attempted_primary: dict = field(default_factory=dict)
    best_locator: dict | None = None

    @property
    def pixels(self):
        return self.best_sample['selected_surface_pixels'] if self.best_sample else 0


def _resume_scene_frame(state, prepared, work, stages, check_budget):
    """Recover the spent SCENE view's original evidence without retaining raster arrays."""
    check_budget('focus_before_resume_frame_validation')
    started = time.perf_counter_ns()
    retired = next((frame for frame in state.verified if frame['view_name'] == 'SCENE'), None)
    scene_frame = None
    try:
        if (retired is None or retired['host_binding_sha256'] != prepared.binding['binding_sha256']
                or retired['source_revision'] != prepared.binding['scene_revision']
                or retired['image_ref'] != 'source-region-image:' + fingerprint((
                    prepared.region_ref['region_id'], retired['frame_identity'], retired['image_sha256']))
                or Path(retired['image_path']).stat().st_size != retired['PNG_bytes']
                or Path(retired['arrays_path']).stat().st_size != retired['compressed_array_file_bytes']):
            raise ValueError('focus_resume_frame_binding_mismatch')
        buffers = prepared.images.validate_frame(retired, _diagnostics=work)
        if 'triangle_ids' in buffers:
            scene_frame = retired, buffers
            work.update(focus_resume_PNG_bytes=retired['PNG_bytes'],
                        focus_resume_NPZ_bytes=retired['compressed_array_file_bytes'])
    except (OSError, ValueError):
        pass
    stages['focus_resume_frame_validation'] = dict(**_interval(started),
        status='verified' if scene_frame is not None else 'unavailable')
    check_budget('focus_after_resume_frame_validation')
    if scene_frame is None:
        # The attempted view stays charged. Neither a missing frame nor its old
        # pixel count can substantiate current visibility or guide a new view.
        if retired is not None:
            state.verified.remove(retired)
        state.attempted['SCENE'] = None
        state.attempted_primary['SCENE'] = None
        state.best_frame = state.best_sample = state.best_locator = None
    return scene_frame


def observe_focus(captured, selector, focus, directory, context, binding, display, ordered_sha,
                  validation_stage, *, include_image, construction_callback, check_budget,
                  nearest_measurement=None):
    index = _object_index(binding, selector)
    work = dict(raster_attempts=0, raster_completed=0, PNG_bytes=0, NPZ_bytes=0, array_payload_bytes=0,
                local_verified_images=0, temporary_encoded_archive_bytes=0)
    stages = {}
    proposal_scope = None
    edge_scope = None
    scene_frame = None
    verified = None
    task_region = focus.get('task_region') if isinstance(focus, dict) else None
    nearest = task_region is not None and task_region.get('relation') == 'nearest_surface'
    if nearest:
        work.update(surface_pair_count=0, surface_pair_cache_hit=False,
                    focus_component_face_scans=0, focus_component_rows=0, focus_component_value_bytes=0,
                    focus_view_probe_views=0, focus_view_probe_samples=0,
                    focus_tilt_probe_views=0, focus_tilt_probe_samples=0,
                    focus_aperture_probe_views=0, focus_aperture_probe_samples=0,
                    focus_thick_aperture_probe_views=0, focus_thick_aperture_probe_samples=0,
                    focus_channel_throat_probe_views=0, focus_channel_throat_probe_samples=0)

    def select():
        started = time.perf_counter_ns()
        mesh = captured['meshes'][index]
        task = None
        if task_region is not None:
            if nearest:
                options = {} if nearest_measurement is None else {'nearest_measurement': nearest_measurement}
                task = _select_nearest_surface(captured, binding, index, task_region, ordered_sha,
                                               context.scene_cache, work, stages, check_budget, **options)
            else:
                task = select_task_region(captured, binding, index, task_region, check_budget)
            source_index = task['primary_source_triangle_index']
            normal = task['front_normal_world']
            selected = task['source_triangle_indices']
        else:
            winner = select_triangle(mesh, focus, check_budget)
            source_index, normal = winner if winner is not None else (None, None)
            selected = [source_index]
        stages['focus_selection'] = _interval(started)
        if source_index is None:
            return FocusState(None, [], task_region=task)
        reference = _source_ref(captured, binding, index, selected, ordered_sha)
        scene = CAMERA_DIRECTIONS['SCENE']
        directions = [('SCENE', scene)]
        if np.linalg.norm(normal - np.asarray(scene) / np.linalg.norm(scene)) > 1e-12:
            directions.append(('FOCUS', normal))
        corners = [vector(mesh['vertices'][v]) for v in mesh['faces'][source_index]]
        centroid = [float(sum(axis) / 3) for axis in zip(*corners)]
        return FocusState(reference, directions, centroid, normal, task_region=task)

    state, selection_hit = context.prepared('focus_state', select)
    task = state.task_region
    work['focus_selections'] = int(not selection_hit)
    reason = 'image_not_requested'
    if state.source_ref is None:
        reason = ('no_matching_nondegenerate_source_triangle' if task is None else task['empty_reason'])
    elif display['status'] != 'captured':
        reason = display['reason']
    elif not display['participation_mask'][index]:
        reason = 'selected_object_not_displayed'
    elif include_image and binding['capture_state'] is None:
        reason = 'capture_generation_unavailable'
    elif include_image:
        directions = state.directions
        # If SCENE already points along the normal, allow a side as the only
        # useful second frame. An interrupted SCENE supplies no probe trigger.
        if nearest and len(directions) == 1 and ('SCENE' not in state.attempted
                or type(state.attempted['SCENE']) is int):
            directions = [*directions, ('FOCUS', state.normal)]
        if len(state.attempted) < len(directions) and state.pixels < _MIN_SURFACE_PIXELS:
            prepared = prepare_region(captured, {'region_ref': state.source_ref}, check_budget,
                _binding=binding, _validated_region_ref=True, _scene_validation_stage=validation_stage,
                _camera_directions=state.directions)
            prepared.images = _region_image_store(prepared, directory, display)

        def charge(name):
            construction_callback(name)
            # An interrupted construction spends its view. A never-started one is still available.
            state.attempted[name] = None
            if task is not None:
                state.attempted_primary[name] = None

        def retain_frame(frame, buffers):
            nonlocal scene_frame, verified
            verified = frame, buffers
            if nearest and frame['view_name'] == 'SCENE':
                scene_frame = verified

        pixel_options = {} if task is None else {
            'primary_source_triangle_index': task['primary_source_triangle_index']}
        for name, _ in directions:
            if state.pixels >= _MIN_SURFACE_PIXELS:
                break
            if name in state.attempted:
                continue
            check_budget('focus_before_view')
            frame_source = prepared
            if nearest and name == 'FOCUS' and type(state.attempted.get('SCENE')) is int:
                if scene_frame is None:
                    scene_frame = _resume_scene_frame(state, prepared, work, stages, check_budget)
                side, retry_normal, proposal_scope, edge_scope = _focus_second_view(
                    prepared, state.normal, display, work, stages, check_budget,
                    reference_index=task['reference']['object_index'], scene_frame=scene_frame)
                if side is None and not retry_normal:
                    break
                if side is not None:
                    # The first frame keeps its original camera binding. Bind
                    # the second frame to exactly the camera used for voting.
                    started = time.perf_counter_ns()
                    frame_source = prepare_region(captured, {'region_ref': state.source_ref}, check_budget,
                        _binding=binding, _validated_region_ref=True, _normalized_from=prepared,
                        _scene_validation_stage=validation_stage,
                        _camera_directions=[(name, side['direction_rational'])])
                    if frame_source.cameras['views'] != [dict(side, name=name)]:
                        raise ValueError('focus_second_view_camera_binding_mismatch')
                    frame_source.images = _region_image_store(frame_source, directory, display)
                    stages['focus_second_view_preparation'] = _interval(started)
            frame, sample = _capture_region_frame(
                frame_source, name, None, display, work, stages, charge, check_budget, sampled_pixel=True,
                _verified_frame_callback=retain_frame, **pixel_options)
            pixels = sample['selected_surface_pixels']
            state.attempted[name] = pixels
            if task is not None:
                state.attempted_primary[name] = sample['primary_surface_pixels']
            state.verified.append(frame)
            if state.best_frame is None or pixels > state.pixels:
                state.best_frame = frame
                state.best_sample = {key: sample[key] for key in
                    ('view_name', 'frame_identity', 'image_ref', 'selected_surface_pixels', 'sampled_pixel',
                     'primary_surface_pixels') if key in sample}
                state.best_sample.update(target_world_m=frame['pose']['target_world_m'],
                                         target_to_eye_unit=frame['pose']['target_to_eye_unit'])
                state.best_locator = None
                count = sample.get('primary_surface_pixels', pixels)
                if count >= _MIN_SURFACE_PIXELS:
                    primary = (task['primary_source_triangle_index'] if task is not None
                               else state.source_ref['source_triangle_indices'][0])
                    offset = int(frame_source.images._patch_mapping['arrays']['face_patch_offsets'][index])
                    state.best_locator = _create_focus_locator(
                        verified[0], verified[1], index, primary, offset, count, work, stages, check_budget)
            verified = None
        reason = 'sample_target_met' if state.pixels >= _MIN_SURFACE_PIXELS else 'view_budget_exhausted'
    check_budget('focus_before_result')
    frame = state.best_frame if include_image else None
    work['frame_reuses'] = int(frame is not None and not work['raster_attempts'])
    facts = {'selection': focus, 'object': binding['objects'][index], 'region_ref': state.source_ref,
             'source_triangle_centroid_world_m': state.centroid, 'front_normal_world': state.normal,
             'scope': 'one_current_evaluated_source_triangle', 'stop_reason': reason,
             'minimum_sample_pixels': _MIN_SURFACE_PIXELS, 'complete_surface_visibility': 'unknown',
             'views': [{'view_name': name, 'verified_pixels': count} for name, count in state.attempted.items()],
             'sample': state.best_sample if frame is not None else None}
    if task is not None:
        if nearest:
            facts['nearest_surface'] = task['nearest_surface']
        else:
            facts['scope'] = 'multiple_current_evaluated_source_triangles'
        facts.update(primary_source_triangle_index=task['primary_source_triangle_index'],
                     task_source_triangle_indices=task['source_triangle_indices'],
                     reference=task['reference'], selection_policy=task['selection_policy'])
        for view in facts['views']:
            view['primary_verified_pixels'] = state.attempted_primary[view['view_name']]
    response_binding = {key: binding[key] for key in
                        ('document_epoch', 'capture_state', 'source_binding_sha256', 'scene_revision', 'capture_scope')}
    response_binding['display_identity'] = display['identity']
    if frame is not None:
        response_binding.update(camera_identity=frame['candidate_identity'], binding_sha256=frame['host_binding_sha256'])
    result = dict(result_kind='active_observation', observation_status='directed_focus',
                status={'sample_target_met': 'complete', 'image_not_requested': 'predicted'}.get(reason, 'unknown'),
                binding=response_binding, facts={'focus': facts}, work=work, stages=stages,
                frames=[frame] if frame is not None else [], constructed_frames=state.verified if include_image else [],
                read_only=True, execution_authority=False)
    if frame is not None and state.best_locator is not None:
        result['focus_locator'] = state.best_locator
    if proposal_scope is not None:
        # Kept in the producer receipt; the public projection uses its
        # existing diagnostic field allowlist.
        result['focus_proposal_geometry'] = proposal_scope
    if edge_scope is not None:
        result['focus_occluder_edge'] = edge_scope
    return result


def _validate_nearest_surface_focus(focus, binding):
    nearest = focus['nearest_surface']
    reference = focus['region_ref']
    primary = focus['primary_source_triangle_index']
    rows = focus['task_source_triangle_indices']
    if nearest['status'] == 'unknown':
        if reference is not None or primary is not None or rows or 'component' in nearest:
            raise ValueError('nearest_surface_focus_source_binding_mismatch')
        return
    witness = nearest['witness']
    if (nearest['status'] != 'measured' or binding['capture_state'] is None or type(primary) is not int
            or reference is None or rows != [primary] or reference['source_triangle_indices'] != rows
            or reference['document_epoch'] != binding['document_epoch']
            or reference['capture_generation'] != _generation(binding)
            or witness['ordered_geometry_sha256'] != reference['ordered_geometry_sha256']
            or witness['a']['source_triangle_index'] != primary
            or any(witness['a'][key] != reference[key] for key in ('host_id', 'instance_id'))
            or any(witness[label][key] != obj[key]
                   for label, obj in zip(('a', 'b'), (focus['object'], focus['reference']), strict=True)
                   for key in ('host_id', 'instance_id'))):
        raise ValueError('nearest_surface_focus_source_binding_mismatch')
    _validate_focus_component(nearest, reference, primary)


def _validate_focus_component(nearest, selected, primary):
    component = nearest['component']
    if component.get('scope') != _FOCUS_COMPONENT_SCOPE:
        raise ValueError('focus_component_scope_mismatch')
    if component.get('status') == 'unknown':
        if set(component) != {'status', 'scope', 'reason'}:
            raise ValueError('focus_component_unknown_evidence_mismatch')
        return

    if set(component) != {'status', 'scope', 'region_ref', 'distance_m'} or component['status'] != 'measured':
        raise ValueError('focus_component_evidence_mismatch')
    reference = component['region_ref']
    rows = reference['source_triangle_indices']
    fields = set(selected) - {'source_triangle_indices', 'region_id'}
    if (component['distance_m'] != nearest['distance_m'] or set(reference) != set(selected)
            or any(reference[key] != selected[key] for key in fields)
            or type(rows) is not list or not 1 <= len(rows) <= MAX_SOURCE_REGION_TRIANGLES
            or any(type(row) is not int or row < 0 for row in rows) or sorted(set(rows)) != rows
            or primary not in rows or _focus_component_value_bytes(component) > _FOCUS_COMPONENT_VALUE_BYTES_LIMIT
            or reference['region_id'] != 'source-region:' + fingerprint({
                key: value for key, value in reference.items() if key != 'region_id'})):
        raise ValueError('focus_component_source_binding_mismatch')


def validate_focus_delivery(result, frames):
    focus, binding = result['facts']['focus'], result['binding']
    if 'nearest_surface' in focus:
        _validate_nearest_surface_focus(focus, binding)
    sample = focus['sample']
    if sample is None and not frames:
        return
    if len(frames) != 1 or not isinstance(sample, dict):
        raise ValueError('focus_frame_binding_mismatch')
    frame = frames[0]
    reference = focus['region_ref']
    if (any(sample[key] != frame[key] for key in ('frame_identity', 'image_ref', 'view_name'))
            or any(sample[key] != frame['pose'][key] for key in ('target_world_m', 'target_to_eye_unit'))
            or frame['image_ref'] != 'source-region-image:' + fingerprint((
                reference['region_id'], frame['frame_identity'], frame['image_sha256']))
            or frame['display_identity'] != binding['display_identity']
            or frame['source_revision'] != binding['scene_revision']
            or frame['candidate_identity'] != binding['camera_identity']
            or frame['host_binding_sha256'] != binding['binding_sha256']):
        raise ValueError('focus_frame_binding_mismatch')
    if 'primary_source_triangle_index' in focus:
        primary = focus['primary_source_triangle_index']
        count = sample['primary_surface_pixels']
        selected_pixels = sample['selected_surface_pixels']
        matching_views = [row for row in focus['views'] if row['view_name'] == sample['view_name']]
        if (type(primary) is not int or primary not in reference['source_triangle_indices']
                or focus['task_source_triangle_indices'] != reference['source_triangle_indices']
                or type(count) is not int or type(selected_pixels) is not int
                or not 0 <= count <= selected_pixels
                or len(matching_views) != 1 or matching_views[0]['verified_pixels'] != selected_pixels
                or matching_views[0]['primary_verified_pixels'] != count):
            raise ValueError('focus_task_region_pixel_binding_mismatch')
    anchor = sample.get('sampled_pixel')
    if sample['selected_surface_pixels']:
        if (not isinstance(anchor, dict) or anchor['source_triangle_index'] not in reference['source_triangle_indices']
                or any(type(anchor[key]) is not int or not 0 <= anchor[key] < 512 for key in ('row', 'column'))):
            raise ValueError('focus_pixel_binding_mismatch')
    elif anchor is not None:
        raise ValueError('focus_pixel_binding_mismatch')


def validated_focus_locator(result, frame):
    """Return an authored locator only while its source proof exactly matches delivery."""
    value = result.get('focus_locator')
    if type(value) is not dict or result['status'] != 'complete':
        return None
    try:
        focus = result['facts']['focus']
        reference, sample = focus['region_ref'], focus['sample']
        rows = reference['source_triangle_indices']
        primary = focus.get('primary_source_triangle_index', rows[0] if len(rows) == 1 else None)
        target = focus['object']
        owner = target['object_index']
        if (type(primary) is not int or type(owner) is not int or owner < 0
                or any(target[key] != reference[key] for key in ('host_id', 'instance_id'))):
            return None
        count, contrast = value['visible_source_pixels'], value['contrasting_boundary_pixels']
        source = _focus_locator_source(frame, owner, primary)
        if (any(value[key] != expected for key, expected in source.items())
                or (value['schema'], value['label'], value['scope']) != (_LOCATOR_SCHEMA, _LOCATOR_LABEL, _LOCATOR_SCOPE)
                or not all(type(number) is int for number in (
                    count, contrast, value['PNG_bytes'], value['object_index'], value['source_triangle_index']))
                or count != sample.get('primary_surface_pixels', sample['selected_surface_pixels'])
                or count < _MIN_SURFACE_PIXELS or not 0 <= contrast < _MIN_BOUNDARY_PIXELS
                or not 0 < value['PNG_bytes'] <= 512 * 512 * 4
                or value['image_path'] != str(_focus_locator_path(frame))):
            return None
        digests = value['mask_sha256'], value['image_sha256']
        if (not all(type(sha) is str and len(sha) == 64 and all(c in '0123456789abcdef' for c in sha)
                    for sha in digests)
                or digests[1] == frame['image_sha256']
                or value['locator_identity'] != _focus_locator_identity(source, *digests, count, contrast)):
            return None
        constructed = [f for f in result['constructed_frames'] if f['frame_identity'] == frame['frame_identity']
                       or f['image_ref'] == frame['image_ref']]
        if constructed != [frame]:
            return None
        return {key: value[key] for key in (*source, 'schema', 'label', 'scope', 'locator_identity', 'image_path',
            'image_sha256', 'PNG_bytes', 'visible_source_pixels', 'contrasting_boundary_pixels', 'mask_sha256')}
    except (IndexError, KeyError, TypeError, ValueError):
        return None
