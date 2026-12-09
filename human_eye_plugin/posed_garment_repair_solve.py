"""Propose a bounded cloth correction from registered, evaluated pose evidence.

The planes of live crossing pairs constrain an amplitude. Same-material cloth
at clear poses on either side provides the movement direction. These planes
are local constraints on open surfaces, not a solid model or contact proof.
"""

from bisect import bisect_left
from collections import defaultdict
from dataclasses import dataclass

import numpy as np


_CLEARANCE_MM = 0.005
_MIN_PLANAR_RANK_RATIO = 1e-4
_MAX_AFFINE_CONDITION = 1000.
_VERTEX_LIMIT_MM = 4.
_STROKE_LIMIT_MM = 8.
_POSITIVE_GAP = {"measured_positive_near_gap", "above_near_threshold"}


@dataclass(frozen=True)
class _Plane:
    sample: dict
    closest_clear: tuple
    sleeve_row: int
    arm_row: int
    corners: tuple
    outward: np.ndarray
    signed_mm: np.ndarray


def _complete(sample):
    inspection = sample["inspection"]
    return (inspection["status"] == "observed"
            and inspection["pair_coverage"]["complete"]
            and not inspection["marginal_intersection_pairs"])


def _verified_clear(sample):
    inspection = sample["inspection"]
    return (_complete(sample) and not inspection["crossing_pairs"]
            and not inspection["boundary_touch_pairs"] and not inspection["coplanar_overlap_pairs"]
            and inspection["clearance"]["status"] in _POSITIVE_GAP)


def _world(sample, role, vertices, world_to_mm):
    mesh = sample["meshes"][role]
    matrix = mesh["matrix"]
    points = mesh["points"][list(vertices)]
    return (points @ matrix[:3, :3].T + matrix[:3, 3]) * world_to_mm


def _face(sample, role, row, corners, world_to_mm):
    actual = sample["meshes"][role]["triangles"][row]
    if not np.array_equal(actual, corners):
        raise ValueError("material_face_changed_across_poses")
    return _world(sample, role, corners, world_to_mm)


def _normal(face):
    normal = np.cross(face[1] - face[0], face[2] - face[0])
    size = np.linalg.norm(normal)
    if not np.isfinite(size) or size <= 0.:
        raise ValueError("arm_plane_unverified")
    return normal / size


def _pair_plane(sample, clear, witness, world_to_mm):
    sleeve = witness["sleeve"]
    arm = witness["arm"]
    corners = tuple(sleeve["vertices"])
    barycentric = np.array(sleeve["barycentric"], dtype=np.float64)
    clear_projections = []
    for reference in clear:
        reference_sleeve = _face(reference, "sleeve", sleeve["triangle"], corners, world_to_mm)
        reference_arm = _face(reference, "arm", arm["triangle"], arm["vertices"], world_to_mm)
        material_point = barycentric @ (reference_sleeve - reference_arm[0])
        clear_projections.append(float(material_point @ _normal(reference_arm)))
    if min(clear_projections) >= _CLEARANCE_MM:
        orientation = 1.
    elif max(clear_projections) <= -_CLEARANCE_MM:
        orientation = -1.
    else:
        raise ValueError("clear_poses_do_not_agree_on_local_arm_side")
    current_sleeve = _face(sample, "sleeve", sleeve["triangle"], corners, world_to_mm)
    current_arm = _face(sample, "arm", arm["triangle"], arm["vertices"], world_to_mm)
    outward = orientation * _normal(current_arm)
    signed_mm = (current_sleeve - current_arm[0]) @ outward
    return _Plane(sample, clear, sleeve["triangle"], arm["triangle"], corners, outward, signed_mm)


def _rest_map(sample, vertex):
    source = sample["evaluated_world_from_native"]
    result = source(vertex) if callable(source) else source.get(vertex)
    matrix = np.asarray(result, dtype=np.float64)
    if (matrix.shape != (3, 3) or not np.isfinite(matrix).all()
            or np.linalg.cond(matrix) > _MAX_AFFINE_CONDITION):
        raise ValueError("native_deformation_map_unverified")
    return matrix


def _transported_delta(sample, reference, vertex, anchors, world_to_mm):
    previous = _world(reference, "sleeve", [vertex, *anchors], world_to_mm)
    current = _world(sample, "sleeve", [vertex, *anchors], world_to_mm)
    p_center = previous[1:].mean(axis=0)
    q_center = current[1:].mean(axis=0)
    p, q = previous[1:] - p_center, current[1:] - q_center
    left, singular, right = np.linalg.svd(p.T @ q)
    if singular[0] <= 0. or singular[1] <= _MIN_PLANAR_RANK_RATIO * singular[0]:
        raise ValueError("cloth_boundary_transport_rank_unverified")
    if np.linalg.det(left @ right) < 0.:
        left[:, -1] *= -1.
    rotation = left @ right
    residual = float(np.sqrt(np.mean(np.sum((p @ rotation - q) ** 2, axis=1))))
    return (previous[0] - p_center) @ rotation - (current[0] - q_center), residual


def _anchors(adjacency, vertex, crossed_corners):
    first = adjacency[vertex]
    second = set().union(first, *(adjacency[index] for index in first))
    return sorted(second - crossed_corners)


def _direction(vertex, planes, adjacency, crossed_corners, world_to_mm):
    anchors = _anchors(adjacency, vertex, crossed_corners)
    if len(anchors) < 3:
        return None
    directions = []
    evidence = []
    for plane in planes:
        frame = plane.sample["frame"]
        left, right = plane.closest_clear
        steps = [_transported_delta(plane.sample, clear, vertex, anchors, world_to_mm)
                 for clear in plane.closest_clear]
        gain = [float(delta @ plane.outward) for delta, _ in steps]
        error = [max(_CLEARANCE_MM, 3. * residual) for _, residual in steps]
        if any(component <= bound for component, bound in zip(gain, error)):
            continue
        t = (frame - left["frame"]) / (right["frame"] - left["frame"])
        world_delta_mm = (1. - t) * steps[0][0] + t * steps[1][0]
        native_delta = np.linalg.solve(_rest_map(plane.sample, vertex), world_delta_mm / world_to_mm)
        directions.append(native_delta / np.linalg.norm(native_delta))
        evidence.append({"frame": frame, "sleeve_triangle": plane.sleeve_row, "arm_triangle": plane.arm_row,
                         "clear_frames": [left["frame"], right["frame"]], "outward_relief_mm": gain,
                         "boundary_fit_error_limit_mm": error})
    if not directions:
        return None
    direction = np.sum(directions, axis=0)
    size = np.linalg.norm(direction)
    if size <= 0. or any(float(direction @ candidate) <= 0. for candidate in directions):
        raise ValueError("cloth_relief_directions_conflict")
    return direction / size, {"boundary_vertices": anchors, "support": evidence}


def _amplitude(vertex, direction, planes, crossing, world_to_mm):
    lower, upper = 0., float("inf")
    for plane in planes:
        distance = float(plane.signed_mm[plane.corners.index(vertex)])
        slope = float(plane.outward @ (_rest_map(plane.sample, vertex) @ direction)) * world_to_mm
        required = _CLEARANCE_MM - distance
        if slope > 0.:
            lower = max(lower, required / slope)
        elif slope < 0.:
            upper = min(upper, required / slope)
        elif required > 0.:
            raise ValueError("cloth_relief_cannot_clear_supported_plane")
    if not 0. < lower <= upper:
        raise ValueError("cloth_relief_plane_constraints_conflict")
    delta = lower * direction
    predicted_max_mm = world_to_mm * max(
        float(np.linalg.norm(_rest_map(sample, vertex) @ delta)) for sample in crossing)
    if not np.isfinite(predicted_max_mm) or predicted_max_mm > _VERTEX_LIMIT_MM:
        raise ValueError("cloth_relief_exceeds_vertex_allowance")
    return delta, predicted_max_mm


def _solve(samples, sleeve_rows, writable_vertices, world_to_mm, checkpoint):
    if not samples or not np.isfinite(world_to_mm) or world_to_mm <= 0.:
        raise ValueError("cloth_pose_input_unverified")
    if any(a["frame"] >= b["frame"] for a, b in zip(samples, samples[1:])):
        raise ValueError("cloth_pose_frames_unordered")
    if not all(_complete(sample) for sample in samples):
        raise ValueError("cloth_pose_contact_coverage_incomplete")
    crossing = [sample for sample in samples if sample["inspection"]["crossing_pairs"]]
    if not crossing:
        return {"status": "unchanged", "reason": "no_certified_crossing", "displacements": {}}

    clear = [sample for sample in samples if _verified_clear(sample)]
    clear_frames = [sample["frame"] for sample in clear]
    sleeve_rows = set(sleeve_rows)
    writable = set(writable_vertices)
    adjacency = defaultdict(set)
    triangles = crossing[0]["meshes"]["sleeve"]["triangles"]
    for row in sleeve_rows:
        a, b, c = map(int, triangles[row])
        adjacency[a].update((b, c))
        adjacency[b].update((a, c))
        adjacency[c].update((a, b))

    planes_by_vertex = defaultdict(list)
    crossed_corners = set()
    for sample in crossing:
        checkpoint("cloth_crossing_planes")
        insertion = bisect_left(clear_frames, sample["frame"])
        if insertion in (0, len(clear)):
            raise ValueError("cloth_crossings_not_bracketed_by_verified_clear_poses")
        closest = clear[insertion - 1], clear[insertion]
        inspection = sample["inspection"]
        witnesses = [w for w in inspection["witnesses"] if w["relation"] == "transverse_crossing"]
        if len(witnesses) != inspection["crossing_pairs"]:
            raise ValueError("cloth_crossing_witnesses_incomplete")
        for witness in witnesses:
            plane = _pair_plane(sample, closest, witness, world_to_mm)
            if plane.sleeve_row not in sleeve_rows:
                raise ValueError("cloth_crossing_not_in_registered_scope")
            crossed_corners.update(plane.corners)
            for vertex in plane.corners:
                planes_by_vertex[vertex].append(plane)

    displacements, magnitudes, evidence = {}, {}, {}
    for vertex in sorted(crossed_corners & writable):
        checkpoint("cloth_boundary_relief")
        planes = planes_by_vertex[vertex]
        adverse = [plane for plane in planes if plane.signed_mm[plane.corners.index(vertex)] < -_CLEARANCE_MM]
        if not adverse:
            continue
        fitted = _direction(vertex, adverse, adjacency, crossed_corners, world_to_mm)
        if not fitted:
            continue
        direction, support = fitted
        delta, predicted_max_mm = _amplitude(vertex, direction, planes, crossing, world_to_mm)
        displacements[vertex] = delta.tolist()
        magnitudes[vertex] = predicted_max_mm
        evidence[vertex] = support
    if not displacements:
        raise ValueError("no_licensed_vertex_with_supported_outward_cloth_relief")
    if sum(magnitudes.values()) > _STROKE_LIMIT_MM:
        raise ValueError("cloth_relief_exceeds_stroke_allowance")

    return {"status": "ready", "displacements": displacements, "evidence": evidence,
            "predicted_vertex_max_mm": magnitudes, "predicted_total_bound_mm": sum(magnitudes.values()),
            "crossed_corner_count": len(crossed_corners), "geometric_validation_required": True}


def solve(samples, sleeve_rows, writable_vertices, units_m, checkpoint=lambda _stage: None):
    """Return a proposed native shape-key delta by vertex without changing a pose.

    Samples are sorted dicts with `frame`, evaluated 095 `meshes` and
    `inspection`, and an `evaluated_world_from_native` map or function for
    crossing samples. The map contains linear displacements in Blender units.
    The proposal still requires full readback under the actual temporal layer.
    """
    try:
        return _solve(samples, sleeve_rows, writable_vertices, float(units_m) * 1000., checkpoint)
    except (ValueError, np.linalg.LinAlgError) as exc:
        return {"status": "unknown", "reason": str(exc), "displacements": {}}
