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


class _FixedClothUnsupported(ValueError):
    def __init__(self, reason, **measurements):
        super().__init__(reason)
        self.measurements = measurements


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


def _cloth_components(samples, sleeve_rows):
    rows = sorted(sleeve_rows)
    first = samples[0]["meshes"]["sleeve"]
    triangles = first["triangles"][rows]
    material = None
    for sample in samples:
        mesh = sample["meshes"]["sleeve"]
        assigned = np.asarray(mesh.get("materials"))
        if assigned.shape != (len(mesh["triangles"]),) or assigned.dtype.kind not in "iu":
            raise _FixedClothUnsupported("cloth_face_materials_unverified", frame=sample["frame"])
        if material is None:
            material = assigned[rows]
        if (mesh["object"] != first["object"] or not np.array_equal(mesh["triangles"][rows], triangles)
                or not np.array_equal(mesh["polygons"][rows], first["polygons"][rows])
                or not np.array_equal(assigned[rows], material)):
            raise _FixedClothUnsupported("cloth_source_faces_or_material_changed", frame=sample["frame"])

    # A shared corner alone does not prove that two sheets are one cloth patch.
    edges = defaultdict(list)
    for row, (a, b, c), slot in zip(rows, triangles, material, strict=True):
        for one, two in ((a, b), (b, c), (c, a)):
            edges[(int(slot), int(min(one, two)), int(max(one, two)))].append(row)
    adjacent = defaultdict(set)
    for pair in edges.values():
        if len(pair) == 2:
            a, b = pair
            adjacent[a].add(b)
            adjacent[b].add(a)
    assigned_component = {}
    for root in rows:
        if root in assigned_component:
            continue
        local = defaultdict(set)
        stack = [root]
        while stack:
            row = stack.pop()
            if row in assigned_component:
                continue
            assigned_component[row] = local
            a, b, c = map(int, first["triangles"][row])
            local[a].update((b, c))
            local[b].update((a, c))
            local[c].update((a, b))
            stack.extend(adjacent[row])
    return assigned_component


def _fixed_cloth_anchors(vertex, planes, components, crossed_corners, writable):
    patch = components[planes[0].sleeve_row]
    if any(components[plane.sleeve_row] is not patch for plane in planes):
        raise _FixedClothUnsupported("cloth_crossing_spans_distinct_material_patches", vertex=vertex)
    nearby = set(_anchors(patch, vertex, {vertex}))
    fixed = sorted((nearby & crossed_corners) - writable)
    return sorted((nearby - crossed_corners) | set(fixed)), fixed


def _checked_transport(plane, reference, vertex, anchors, fixed, world_to_mm):
    sample = plane.sample
    displacement, rms = _transported_delta(sample, reference, vertex, anchors, world_to_mm)
    gain = float(displacement @ plane.outward)
    error = max(_CLEARANCE_MM, 3. * rms)
    validators = []
    for fixed_vertex in fixed:
        others = [index for index in anchors if index != fixed_vertex]
        detail = {"frame": sample["frame"], "clear_frame": reference["frame"], "vertex": vertex,
                  "held_out_vertex": fixed_vertex}
        try:
            residual, fit_rms = _transported_delta(sample, reference, fixed_vertex, others, world_to_mm)
        except ValueError as exc:
            raise _FixedClothUnsupported("cloth_fixed_neighbor_holdout_rank_unverified", **detail) from exc
        held_out_error = float(np.linalg.norm(residual))
        limit = max(2. * _CLEARANCE_MM, 3. * fit_rms)
        if held_out_error > limit:
            raise _FixedClothUnsupported("cloth_fixed_neighbor_holdout_disagrees", **detail,
                                         held_out_error_mm=held_out_error, holdout_limit_mm=limit)
        alternate, _ = _transported_delta(sample, reference, vertex, others, world_to_mm)
        gain = min(gain, float(alternate @ plane.outward))
        error = max(error, 3. * fit_rms, 3. * held_out_error)
        validators.append({"held_out_vertex": fixed_vertex, "held_out_error_mm": held_out_error,
                           "holdout_limit_mm": limit})
    return displacement, gain, error, validators


def _direction(vertex, planes, anchors, world_to_mm, fixed=()):
    if fixed and len(anchors) < 4:
        raise _FixedClothUnsupported("cloth_fixed_neighbor_count_insufficient", vertex=vertex,
                                     anchor_count=len(anchors), fixed_corner_count=len(fixed))
    if len(anchors) < 3:
        return None
    directions = []
    evidence = []
    for plane in planes:
        frame = plane.sample["frame"]
        left, right = plane.closest_clear
        steps = [_checked_transport(plane, clear, vertex, anchors, fixed, world_to_mm)
                 for clear in plane.closest_clear]
        gain = [step[1] for step in steps]
        error = [step[2] for step in steps]
        if any(component <= bound for component, bound in zip(gain, error)):
            continue
        t = (frame - left["frame"]) / (right["frame"] - left["frame"])
        world_delta_mm = (1. - t) * steps[0][0] + t * steps[1][0]
        native_delta = np.linalg.solve(_rest_map(plane.sample, vertex), world_delta_mm / world_to_mm)
        directions.append(native_delta / np.linalg.norm(native_delta))
        record = {"frame": frame, "sleeve_triangle": plane.sleeve_row, "arm_triangle": plane.arm_row,
                  "clear_frames": [left["frame"], right["frame"]], "outward_relief_mm": gain,
                  "boundary_fit_error_limit_mm": error}
        if fixed:
            record["fixed_neighbor_validation"] = [step[3] for step in steps]
        evidence.append(record)
    if not directions:
        return None
    direction = np.sum(directions, axis=0)
    size = np.linalg.norm(direction)
    if size <= 0. or any(float(direction @ candidate) <= 0. for candidate in directions):
        raise ValueError("cloth_relief_directions_conflict")
    report = {"boundary_vertices": anchors, "support": evidence}
    if fixed:
        report["fixed_crossing_corners_read_only"] = fixed
    return direction / size, report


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


def _weight_bounds(samples, planes_by_vertex, displacements, world_to_mm, checkpoint):
    bounds = {sample["frame"]: ([0., 1.] if sample["inspection"]["crossing_pairs"] else [0., 0.])
              for sample in samples}
    for vertex, delta in displacements.items():
        checkpoint("cloth_pose_dose_bounds")
        for plane in planes_by_vertex[vertex]:
            distance = float(plane.signed_mm[plane.corners.index(vertex)])
            gain = float(plane.outward @ (_rest_map(plane.sample, vertex) @ delta)) * world_to_mm
            required = _CLEARANCE_MM - distance
            interval = bounds[plane.sample["frame"]]
            if gain > 0.:
                interval[0] = max(interval[0], required / gain)
            elif gain < 0.:
                interval[1] = min(interval[1], required / gain)
            elif required > 0.:
                raise ValueError("cloth_pose_dose_constraints_conflict")
    # The same frozen delta was already evaluated by _amplitude. Recomputing
    # its scalar projection can round a unit bound by a few binary64 ulps.
    epsilon = 64. * np.finfo(np.float64).eps
    for frame, (lower, upper) in bounds.items():
        if not np.isfinite((lower, upper)).all() or lower > upper + epsilon:
            raise _FixedClothUnsupported("cloth_pose_dose_constraints_conflict", frame=frame,
                                         minimum_weight=lower, maximum_weight=upper)
        bounds[frame][0] = min(lower, upper)
    return bounds


def _solve(samples, sleeve_rows, writable_vertices, world_to_mm, checkpoint, fixed_cloth_anchors):
    if not samples or not np.isfinite(world_to_mm) or world_to_mm <= 0.:
        raise ValueError("cloth_pose_input_unverified")
    if any(a["frame"] >= b["frame"] for a, b in zip(samples, samples[1:])):
        raise ValueError("cloth_pose_frames_unordered")
    if not all(_complete(sample) for sample in samples):
        raise ValueError("cloth_pose_contact_coverage_incomplete")
    crossing = [sample for sample in samples if sample["inspection"]["crossing_pairs"]]
    if not crossing:
        result = {"status": "unchanged", "reason": "no_certified_crossing", "displacements": {}}
        if fixed_cloth_anchors:
            result["frame_weight_bounds"] = {sample["frame"]: [0., 0.] for sample in samples}
        return result

    clear = [sample for sample in samples if _verified_clear(sample)]
    clear_frames = [sample["frame"] for sample in clear]
    sleeve_rows = set(sleeve_rows)
    writable = set(writable_vertices)
    components = _cloth_components(samples, sleeve_rows) if fixed_cloth_anchors else None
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
        if components is None:
            anchors, fixed = _anchors(adjacency, vertex, crossed_corners), ()
        else:
            anchors, fixed = _fixed_cloth_anchors(vertex, planes, components, crossed_corners, writable)
        fitted = _direction(vertex, adverse, anchors, world_to_mm, fixed)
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

    result = {"status": "ready", "displacements": displacements, "evidence": evidence,
              "predicted_vertex_max_mm": magnitudes, "predicted_total_bound_mm": sum(magnitudes.values()),
              "crossed_corner_count": len(crossed_corners), "geometric_validation_required": True}
    if fixed_cloth_anchors:
        result["frame_weight_bounds"] = _weight_bounds(samples, planes_by_vertex, displacements, world_to_mm, checkpoint)
    return result


def solve(samples, sleeve_rows, writable_vertices, units_m, checkpoint=lambda _stage: None, *, fixed_cloth_anchors=False):
    """Return a proposed native shape-key delta by vertex without changing a pose.

    Samples are sorted dicts with `frame`, evaluated 095 `meshes` and
    `inspection`, and an `evaluated_world_from_native` map or function for
    crossing samples. The map contains linear displacements in Blender units.
    The fixed-cloth mode also requires an evaluated sleeve `materials` array
    indexed by native triangle row. Every proposal requires full readback.
    """
    try:
        return _solve(samples, sleeve_rows, writable_vertices, float(units_m) * 1000., checkpoint, fixed_cloth_anchors)
    except _FixedClothUnsupported as exc:
        return {"status": "unknown", "reason": str(exc), "displacements": {}, "fixed_cloth_evidence": exc.measurements}
    except (ValueError, np.linalg.LinAlgError) as exc:
        return {"status": "unknown", "reason": str(exc), "displacements": {}}
