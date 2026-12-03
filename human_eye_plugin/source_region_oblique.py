"""One bounded alternate view of an already delivered source-region sample."""
from dataclasses import replace
from io import BytesIO
import copy
import math
import time

import numpy as np

from .active_observation import fingerprint
from .active_observation_images import OWNER_SCHEMA, TRIANGLE_ID_SCOPE
from .blender_host import BlenderHostError, _observation_target_cameras
from .registered_frame_pick import _MAX_ARRAYS_BYTES, _MAX_PNG_BYTES, _verified_payload, png_size
from .source_region import _capture_region_frame, _interval, _region_image_store, observe_region

_MIN_ANGLE = 25.
_MAX_ANGLE = 75.
_MAX_ANGLES = 24
_SECONDARY_GRID = 5
_BARYCENTRIC_EPS = 1e-10


def _old_buffers(prepared, card, work):
    png = _verified_payload(card.png_path, card.png_bytes, card.token['image_sha256'], _MAX_PNG_BYTES)
    if png_size(png) != card.size:
        raise ValueError('oblique_prior_png_size_mismatch')
    archive = _verified_payload(card.arrays_path, card.arrays_bytes, card.arrays_sha256, _MAX_ARRAYS_BYTES)
    work.update(prior_PNG_bytes_read=len(png), prior_NPZ_bytes_read=len(archive))
    offsets = np.cumsum([0, *(len(mesh.faces) for mesh in prepared.meshes)])
    with np.load(BytesIO(archive), allow_pickle=False) as data:
        owners, triangles, depth = (data[key] for key in ('owners', 'triangle_ids', 'depth'))
        shape = card.size[::-1]
        if (owners.shape != shape or triangles.shape != shape or depth.shape != shape
                or owners.dtype != np.int32 or triangles.dtype != np.int32 or depth.dtype != np.float64
                or data['owner_schema'].item() != OWNER_SCHEMA
                or data['triangle_id_scope'].item() != TRIANGLE_ID_SCOPE
                or data['owner_mapping_identity'].item() != card.owner_identity
                or data['image_scope_identity'].item() != card.image_scope_identity
                or data['display_identity'].item() != card.source.display_identity
                or tuple(data['display_object_mask'].tolist()) != card.source.mask
                or not np.array_equal(data['face_patch_offsets'], offsets)):
            raise ValueError('oblique_prior_owner_scope_mismatch')
    return owners, triangles, depth, int(offsets[prepared.object_index])


def _axis(pose):
    axis = np.asarray(pose['view_matrix'][2][:3], dtype=np.float64)
    return axis / np.linalg.norm(axis)


def _angle(a, b):
    return math.degrees(math.acos(float(np.clip(a @ b, -1., 1.))))


def _directions(prepared, old, triangle):
    axis = _axis(old)
    ordinary = []
    for pose in prepared.cameras['views']:
        angle = _angle(axis, _axis(pose))
        if _MIN_ANGLE <= angle <= _MAX_ANGLE:
            ordinary.append((abs(angle - 40.), pose['direction_rational']))
    yield from (direction for _, direction in sorted(ordinary, key=lambda item: item[0]))

    normal = np.cross(triangle[1] - triangle[0], triangle[2] - triangle[0])
    # Orient the preferred tangent towards the side visible in the original view.
    if normal @ axis < 0.:
        normal = -normal
    tangent = normal - (normal @ axis) * axis
    if np.linalg.norm(tangent) <= 1e-8 * np.linalg.norm(normal):
        tangent = np.asarray(old['view_matrix'][0][:3], dtype=np.float64)
    tangent = tangent / np.linalg.norm(tangent)
    perpendicular = np.cross(axis, tangent)
    for radius in (29, 39, 55):
        theta = math.radians(radius)
        for azimuth in (0, 60, -60, 120, -120, 180):
            phi = math.radians(azimuth)
            direction = math.cos(theta) * axis + math.sin(theta) * (
                math.cos(phi) * tangent + math.sin(phi) * perpendicular)
            yield [round(float(value) * 1_000_000) for value in direction]


class _ProjectedScene:
    """Intersect arbitrary orthographic lines with the complete displayed source."""
    def __init__(self, prepared, work, check_budget):
        self.meshes = prepared.meshes
        self.display = tuple(prepared.binding['image_scope']['participation_mask'])
        self.work = work
        self.check_budget = check_budget
        self.owners = np.repeat(np.arange(len(self.meshes)), [len(mesh.faces) if shown else 0
                                                              for mesh, shown in zip(self.meshes, self.display)])
        self.rows = np.concatenate([np.arange(len(mesh.faces)) for mesh, shown
                                    in zip(self.meshes, self.display) if shown])

    def set_view(self, pose, *, native=False):
        self.native = native
        self.near, self.far = (pose['clip_start_m'], pose['clip_end_m']) if native else (0., math.inf)
        self.view = np.asarray(pose['view_matrix'], dtype=np.float64)
        self.projection = np.asarray(pose['projection_matrix'], dtype=np.float64)
        self.width, self.height = pose['size_px']
        projected = []
        for mesh, shown in zip(self.meshes, self.display):
            if shown:
                self.check_budget('before_oblique_display_projection')
                pixels, depth = self.project(mesh.vertices)
                projected.append(np.c_[pixels, depth][mesh.faces])
        self.triangles = np.concatenate(projected)
        self.lower = self.triangles[:, :, :2].min(axis=1)
        self.upper = self.triangles[:, :, :2].max(axis=1)
        self.work['projected_display_triangles'] += len(self.triangles)

    def project(self, points):
        camera = points @ self.view[:3, :3].T + self.view[:3, 3]
        ndc = camera @ self.projection[:3, :3].T + self.projection[:3, 3]
        # Blender rasterizes the native image over the full pixel-edge extent.
        # The existing geometric raster instead uses width/height minus one.
        offset = int(not self.native)
        return np.c_[(1 - ndc[:, 1]) * (self.height - offset) / 2 - .5,
                     (ndc[:, 0] + 1) * (self.width - offset) / 2 - .5], -camera[:, 2]

    def first(self, point):
        self.check_budget('before_oblique_first_layer')
        self.work['first_layer_queries'] += 1
        point = np.asarray(point, dtype=np.float64)
        edge = 2e-7
        ids = np.flatnonzero(np.all((self.lower - edge <= point) & (point <= self.upper + edge), axis=1))
        self.work['tested_display_triangles'] += len(ids)
        if not len(ids):
            return None
        a, b, c = self.triangles[ids].transpose(1, 0, 2)
        dy = b[:, 0] - a[:, 0]
        dx = b[:, 1] - a[:, 1]
        ey = c[:, 0] - a[:, 0]
        ex = c[:, 1] - a[:, 1]
        area = dx * ey - dy * ex
        conditioned = np.abs(area) > 8 * np.finfo(np.float64).eps * self.width * self.height
        # A line lying along a nearly collapsed face cannot certify an
        # unambiguous foreground when that face might be in front.
        closest = np.minimum(np.minimum(a[:, 2], b[:, 2]), c[:, 2])
        if self.native:
            farthest = np.maximum(np.maximum(a[:, 2], b[:, 2]), c[:, 2])
            near_parallel = ~conditioned & (farthest >= self.near) & (closest <= self.far)
        else:
            near_parallel = ~conditioned & (closest > 0)
        near_depth = math.inf
        if near_parallel.any():
            qx, qy = point[1] - a[:, 1], point[0] - a[:, 0]
            near_line = np.abs(dx*qy - dy*qx) <= edge * np.hypot(dx, dy)
            other_line = np.abs(ex*qy - ey*qx) <= edge * np.hypot(ex, ey)
            uncertain = near_parallel & near_line & other_line
            if uncertain.any():
                near_depth = float(closest[uncertain].min())

        qx, qy = point[1] - a[:, 1], point[0] - a[:, 0]
        denominator = np.where(conditioned, area, 1.)
        v = (qx * ey - qy * ex) / denominator
        w = (dx * qy - dy * qx) / denominator
        u = 1 - v - w
        hit_depth = u*a[:, 2] + v*b[:, 2] + w*c[:, 2]
        hit = conditioned & (u >= -_BARYCENTRIC_EPS) & (v >= -_BARYCENTRIC_EPS) & (w >= -_BARYCENTRIC_EPS)
        in_depth = ((hit_depth >= self.near) & (hit_depth <= self.far)
                    if self.native else hit_depth > 0.)
        depths = np.where(hit & in_depth, hit_depth, np.inf)
        winner = int(np.argmin(depths))
        depth = float(depths[winner])
        if not math.isfinite(depth):
            return None
        tolerance = max(1e-9, abs(depth)*1e-9)
        if near_depth <= depth + tolerance or np.count_nonzero(depths <= depth + tolerance) != 1:
            return None
        i = ids[winner]
        return int(self.owners[i]), int(self.rows[i]), depth, np.array([u[winner], v[winner], w[winner]])


def _old_sample(scene, prepared, buffers, address):
    owners, triangles, depths, offset = buffers
    owner = int(owners[address])
    row = int(triangles[address]) - offset
    depth = depths[address]
    if owner != prepared.object_index or row not in prepared.source_triangle_indices or not np.isfinite(depth):
        return None
    hit = scene.first(address)
    if hit is None or hit[:2] != (owner, row) or not math.isclose(hit[2], depth, abs_tol=1e-9, rel_tol=1e-9):
        return None
    mesh = prepared.meshes[owner]
    vertices = mesh.vertices[mesh.faces[row]]
    return address, row, hit[3], hit[3] @ vertices


def _interior_samples(buffers, prepared, anchor):
    owners, triangles, depths, offset = buffers
    selected = offset + np.asarray(prepared.source_triangle_indices, dtype=np.intp)
    valid = (owners == prepared.object_index) & np.isfinite(depths) & np.isin(triangles, selected)
    middle = triangles[1:-1, 1:-1]
    interior = valid[1:-1, 1:-1].copy()
    for adjacent in (triangles[:-2, 1:-1], triangles[2:, 1:-1], triangles[1:-1, :-2], triangles[1:-1, 2:]):
        interior &= middle == adjacent
    locations = np.argwhere(interior) + 1
    if not len(locations):
        locations = np.argwhere(valid)
    if not len(locations):
        return []
    low, high = locations.min(axis=0), locations.max(axis=0)
    bins = (locations - low)*_SECONDARY_GRID // (high - low + 1)
    proposed = []
    for x in range(_SECONDARY_GRID):
        for y in range(_SECONDARY_GRID):
            items = locations[(bins[:, 0] == x) & (bins[:, 1] == y)]
            if not len(items):
                continue
            center = items.mean(axis=0)
            position = items[np.argmin(np.sum((items - center)**2, axis=1))]
            rc = tuple(map(int, position))
            if _separated(rc, [anchor]):
                proposed.append(rc)
    return sorted(proposed, key=lambda point: -sum((a-b)**2 for a,b in zip(point, anchor)))


def _separated(point, prior):
    return all(sum((a-b)**2 for a,b in zip(point, other)) >= 4 for other in prior)


def _match(scene, prepared, sample, prior_size, *, primary=False):
    address, row, barycentric, point = sample
    projected, distances = scene.project(point[None, :])
    location = projected[0]
    new_rc = tuple(map(int, np.rint(location))) if np.isfinite(location).all() else None
    if new_rc is None or not (0 <= new_rc[0] < scene.height and 0 <= new_rc[1] < scene.width):
        return None
    continuous = scene.first(location)
    expected_owner = (prepared.object_index, row)
    if (continuous is None or continuous[:2] != expected_owner
            or not math.isclose(continuous[2], distances[0], abs_tol=1e-9, rel_tol=1e-9)):
        if primary and continuous is not None and continuous[2] < distances[0] and not math.isclose(
                continuous[2], distances[0], abs_tol=1e-9, rel_tol=1e-9):
            scene.work['oblique_primary_strictly_blocked'] += 1
        return None
    pixel = scene.first(new_rc)
    if pixel is None or pixel[:2] != expected_owner:
        return None
    return {'source_triangle_index': row, 'point_world_m': point.tolist(),
            'barycentric': barycentric.tolist(),
            'prior_pixel': dict(row=address[0], column=address[1], width=prior_size[0], height=prior_size[1]),
            'new_projected_pixel': dict(row=float(location[0]), column=float(location[1])),
            'new_pixel': dict(row=new_rc[0], column=new_rc[1], width=scene.width, height=scene.height),
            'continuous_camera_depth_m': continuous[2], 'new_pixel_camera_depth_m': pixel[2]}


def _alternate(prepared, cameras):
    binding = copy.deepcopy(prepared.binding)
    cameras.update(schema='active-coverage-source-region-cameras-v1',
                   scope='source_region_fitted_XY_whole_scene_conservative_depth')
    cameras['margin']['square_fit'] = 'selected source triangle world vertices about one common center'
    binding['camera_policy'].update(order=list(cameras['directions']),
        directions={pose['name']: pose['direction_rational'] for pose in cameras['views']})
    for key in ('source_binding_sha256', 'binding_sha256', 'camera_specification', 'camera_identity',
                'geometry_identity', 'ordered_geometry_sha256'):
        del binding[key]
    binding['source_binding_sha256'] = fingerprint(binding)
    binding.update(camera_specification=cameras, camera_identity=fingerprint(cameras),
        geometry_identity=prepared.binding['geometry_identity'],
        ordered_geometry_sha256=prepared.binding['ordered_geometry_sha256'])
    binding['binding_sha256'] = fingerprint(binding)
    return replace(prepared, binding=binding, cameras=cameras, images=None, observation=None)


def observe_oblique(prepared, prior_frame, prior_anchor, directory, *, construction_callback, check_budget):
    """Publish a distinct frame only after finding the original physical anchor again."""
    if ((prior_anchor['width'], prior_anchor['height']) != prior_frame.size
            or prior_anchor['frame_identity'] != prior_frame.token['frame_identity']
            or prior_anchor['image_ref'] != prior_frame.token['image_ref']
            or prior_anchor['view_name'] != prior_frame.view_name
            or not 0 <= prior_anchor['row'] < prior_frame.size[1]
            or not 0 <= prior_anchor['column'] < prior_frame.size[0]
            or prior_frame.source.display_identity != prepared.binding['display_identity']
            or prior_frame.source.ordered_sha256 != prepared.binding['ordered_geometry_sha256']
            or prior_frame.source.mask != tuple(prepared.binding['image_scope']['participation_mask'])
            or not prior_frame.source.mask[prepared.object_index]):
        raise ValueError('oblique_prior_frame_anchor_mismatch')
    return _observe_oblique(prepared, prior_frame, directory, construction_callback, check_budget,
                            prior_anchor=prior_anchor)


def observe_native_point_oblique(prepared, prior_frame, prior_pick, directory, *, construction_callback, check_budget,
                                 proposal_only=False):
    """Trace just the delivered native pixel, using its own camera convention."""
    return _observe_oblique(prepared, prior_frame, directory, construction_callback, check_budget,
                            prior_pick=prior_pick, proposal_only=proposal_only)


def _native_anchor(scene, prepared, prior_pick):
    pixel = prior_pick['pixel']
    rc = pixel['row'], pixel['column']
    hit = scene.first(rc)
    native = prior_pick['hit']
    if hit is None or hit[:2] != (prepared.object_index, native['source_triangle_index']):
        return None
    _, row, depth, barycentric = hit
    mesh = prepared.meshes[prepared.object_index]
    point = barycentric @ mesh.vertices[mesh.faces[row]]
    host_point = np.asarray(native['point_world_m'], dtype=np.float64)
    # Blender's native camera and BVH operate in single precision. Use only
    # the independently intersected binary64 point after checking that reply.
    tolerance = max(1., np.abs(host_point).max(), np.abs(scene.view[:3, 3]).max(), depth) * 2**-20
    if (np.linalg.norm(host_point - point) > tolerance or abs(native['depth_m'] - depth) > tolerance):
        return None
    return rc, row, barycentric, point


def _observe_oblique(prepared, prior_frame, directory, construction_callback, check_budget,
                     *, prior_anchor=None, prior_pick=None, proposal_only=False):
    result = observe_region(prepared, directory, include_image=False, check_budget=check_budget)
    work, stages = result['work'], result['stages']
    work.update(oblique_candidates_tested=0, oblique_primary_strictly_blocked=0,
                first_layer_queries=0, tested_display_triangles=0,
                projected_display_triangles=0, prior_PNG_bytes_read=0, prior_NPZ_bytes_read=0)
    evidence = {'status': 'unknown', 'prior_frame': dict(prior_frame.token),
                'angle_range_degrees': [_MIN_ANGLE, _MAX_ANGLE], 'maximum_candidate_views': _MAX_ANGLES,
                'correspondences': []}
    result['oblique_observation'] = evidence
    result.update(status='partial', observation_status='evidence_insufficient')
    visibility = result['facts']['visibility']
    visibility['reason'] = 'oblique_no_verified_correspondence_in_bounded_search'
    evidence['reason'] = visibility['reason']

    def finish():
        result['generation_work'] = copy.deepcopy(work)
        result['generation_stages'] = copy.deepcopy(stages)
        check_budget('after_oblique_observation')
        return result

    started = time.perf_counter_ns()
    check_budget('before_oblique_prior_artifact')
    buffers = None if prior_pick is not None else _old_buffers(prepared, prior_frame, work)
    if prior_pick is not None:
        evidence['prior_pick'] = prior_pick
        work['prior_PNG_bytes_read'] = prior_pick['work']['PNG_bytes_read']
    check_budget('after_oblique_prior_artifact')
    stages['oblique_prior_artifact'] = _interval(started)

    started = time.perf_counter_ns()
    scene = _ProjectedScene(prepared, work, check_budget)
    native = prior_pick is not None
    old = prior_pick['camera'] if native else prior_frame.pose
    scene.set_view(old, native=native)
    if native:
        primary = _native_anchor(scene, prepared, prior_pick)
    else:
        old_rc = prior_anchor['row'], prior_anchor['column']
        primary = _old_sample(scene, prepared, buffers, old_rc)
    if primary is None or not native and primary[1] != prior_anchor['source_triangle_index']:
        evidence['reason'] = visibility['reason'] = 'oblique_prior_anchor_not_unique_current_front'
        stages['oblique_prior_correspondence'] = _interval(started)
        return finish()
    samples = [] if native else [sample for rc in _interior_samples(buffers, prepared, old_rc)
                                  if (sample := _old_sample(scene, prepared, buffers, rc)) is not None]
    if not native and len(samples) < 2:
        evidence['reason'] = visibility['reason'] = 'oblique_insufficient_distinct_prior_samples'
        stages['oblique_prior_correspondence'] = _interval(started)
        return finish()
    stages['oblique_prior_correspondence'] = _interval(started)

    started = time.perf_counter_ns()
    # Fit XY to the selected triangle and enclose the full scene in depth.
    # The camera builder rejects a view if any bound could touch its near plane.
    bounds = [[mesh.vertices.min(axis=0).tolist(), mesh.vertices.max(axis=0).tolist()] for mesh in prepared.meshes]
    mesh = prepared.meshes[prepared.object_index]
    triangle = mesh.vertices[mesh.faces[primary[1]]]
    vertices = prepared.region_mesh.vertices.tolist()
    axis = _axis(old)
    checked = set()
    chosen = None
    for direction in _directions(prepared, old, triangle):
        if work['oblique_candidates_tested'] >= _MAX_ANGLES:
            break
        check_budget('before_oblique_candidate')
        normalized = np.asarray(direction, dtype=np.float64)
        normalized /= np.linalg.norm(normalized)
        key = tuple(np.round(normalized, decimals=8))
        if key in checked:
            continue
        checked.add(key)
        work['oblique_candidates_tested'] += 1
        try:
            cameras = _observation_target_cameras(vertices, bounds, directions=[('OBLIQUE', direction)])
        except BlenderHostError:
            continue
        pose, = cameras['views']
        angle = _angle(axis, _axis(pose))
        if not _MIN_ANGLE <= angle <= _MAX_ANGLE:
            continue
        scene.set_view(pose)
        first = _match(scene, prepared, primary, prior_frame.size, primary=True)
        if first is None:
            continue
        rows = [first]
        if native:
            chosen = cameras, angle, rows
            break
        for sample in samples:
            hit = _match(scene, prepared, sample, prior_frame.size)
            if hit is None:
                continue
            old_addresses = [(r['prior_pixel']['row'], r['prior_pixel']['column']) for r in rows]
            new_addresses = [(r['new_pixel']['row'], r['new_pixel']['column']) for r in rows]
            new_rc = hit['new_pixel']['row'], hit['new_pixel']['column']
            if _separated(sample[0], old_addresses) and _separated(new_rc, new_addresses):
                rows.append(hit)
            if len(rows) == 3:
                chosen = cameras, angle, rows
                break
        if chosen is not None:
            break
    stages['oblique_search'] = _interval(started)
    if chosen is None:
        return finish()

    cameras, angle, rows = chosen
    if proposal_only:
        # The stock renderer sets its own optical footprint and depth range.
        # Carry forward the bounded directional witness without constructing a
        # geometric image or treating its synthetic pixels as Blender pixels.
        result['_native_oblique_proposal'] = {
            'camera_axes': [axis[:3] for axis in cameras['views'][0]['view_matrix'][:3]],
            'sample': primary,
        }
        return finish()
    alternate = _alternate(prepared, cameras)
    image_scope = alternate.binding['image_scope']
    alternate.images = _region_image_store(alternate, directory, image_scope)
    frame, current = _capture_region_frame(alternate, 'OBLIQUE', None, image_scope, work, stages,
        construction_callback, check_budget, sampled_pixel=True, primary_source_triangle_index=primary[1])
    started = time.perf_counter_ns()
    check_budget('before_oblique_final_raster_witness')
    new_buffers = alternate.images.validate_frame(frame, _diagnostics=work)
    offset = int(alternate.images._patch_mapping['arrays']['face_patch_offsets'][prepared.object_index])
    for row in rows:
        rc = row['new_pixel']['row'], row['new_pixel']['column']
        if (new_buffers['owners'][rc] != prepared.object_index or
                new_buffers['triangle_ids'][rc] != offset + row['source_triangle_index'] or
                not math.isclose(new_buffers['depth'][rc], row['new_pixel_camera_depth_m'], rel_tol=1e-9, abs_tol=1e-9)):
            evidence['reason'] = visibility['reason'] = 'oblique_final_pixel_not_bound_to_same_front_source'
            stages['oblique_final_raster_witness'] = _interval(started)
            return finish()
    stages['oblique_final_raster_witness'] = _interval(started)
    result.update(status='complete', observation_status='locally_observed', frames=[frame],
                  binding=copy.deepcopy(alternate.binding), facts={'region': result['facts']['region'],
                                                                    'visibility': current})
    result['image_delivery']['local_verified'] = 1
    evidence.pop('reason')
    evidence.update(status='observed_same_surface', angle_degrees=angle, correspondences=rows,
                    new_frame={key:frame[key] for key in ('image_ref', 'frame_identity', 'image_sha256')},
                    image_kind='original_geometric_raster',
                    scope='same_continuous_points_and_nearest_pixel_front_layer_samples')
    return finish()


def verify_native_oblique_witness(prepared, proposal, parent, native, receipt, check_budget, work):
    """Independently verify the actual stock projection against the full display."""
    from .registered_frame_pick import NativeAppearanceFrame

    if not isinstance(parent, NativeAppearanceFrame) or not isinstance(receipt, dict):
        return None
    view = np.asarray(native['view_matrix'], dtype=np.float64)
    projection = np.asarray(native['projection_matrix'], dtype=np.float64)
    if (native['projection'] != 'orthographic' or native['size_px'] != list(parent.size)
            or not np.isfinite(view).all() or not np.isfinite(projection).all()
            or view.shape != (4, 4) or projection.shape != (4, 4)
            or not np.array_equal(view[3], [0, 0, 0, 1])
            or not np.array_equal(projection[3], [0, 0, 0, 1])
            or not np.allclose(view[:3, :3], proposal['camera_axes'], rtol=0, atol=2e-6)
            or not 0 < native['clip_start_m'] < native['clip_end_m']):
        return None
    angle = _angle(_axis(parent.native_binding['camera']), _axis(native))
    if not _MIN_ANGLE <= angle <= _MAX_ANGLE:
        return None
    scene = _ProjectedScene(prepared, work, check_budget)
    scene.set_view(native, native=True)
    # Do not let the camera create an apparent opening by clipping a foreground.
    depths = scene.triangles[:, :, 2]
    if not (float(depths.min()) > scene.near and float(depths.max()) < scene.far):
        return None
    match = _match(scene, prepared, proposal['sample'], parent.size, primary=True)
    if (match is None or receipt.get('pixel') != match['new_pixel']
            or receipt.get('object_index') != prepared.object_index
            or receipt.get('source_triangle_index') != match['source_triangle_index']):
        return None
    for actual, expected in (
        (receipt.get('continuous_pixel_rc'), [match['new_projected_pixel'][axis] for axis in ('row', 'column')]),
        (receipt.get('point_world_m'), match['point_world_m']),
        (receipt.get('angle_degrees'), angle),
        (receipt.get('continuous_camera_depth_m'), match['continuous_camera_depth_m']),
        (receipt.get('pixel_camera_depth_m'), match['new_pixel_camera_depth_m']),
    ):
        values = np.asarray(actual, dtype=np.float64)
        if (values.shape != np.shape(expected) or not np.isfinite(values).all()
                or not np.allclose(values, expected, rtol=2e-6, atol=2e-6)):
            return None
    return angle, match
