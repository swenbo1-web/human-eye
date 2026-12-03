"""Read-only paired local sections for a trusted same-face reference registration."""
from __future__ import annotations

from collections import Counter, defaultdict, deque
from fractions import Fraction
from itertools import product
from time import perf_counter_ns

import numpy as np

from .local_refine_profile import _Unknown, _block, _dual, _section


_SECTION_WIDTH_MM = 7.
_PATCH_HEIGHT_MM = 3.
_STEP_MM = .25
_COVERAGE_MIN = .80
_NUMERIC_MM = .008
_FIRST_LAYER_MM = .010
_ANGLE_TOLERANCE_MM = .020
_RIM_CLEARANCE_MM = 1.
_HOLDOUT_MAX_PX = 7.
_MAX_RAY_BOX_ROWS = 8_000_000
_MAX_RAY_FACE_ROWS = 100_000
_COINCIDENT_DEPTH_TOLERANCE = 2e-11
_SIDES = ("reference", "target")


def _need(condition, reason):
    if not condition:
        raise ValueError(reason)


def _unit(value):
    vector = np.asarray(value, dtype=np.float64)
    _need(vector.shape == (3,) and np.isfinite(vector).all() and np.linalg.norm(vector) > 0,
          "registration_camera_direction_invalid")
    return vector / np.linalg.norm(vector)


def _edge_index(triangles):
    edges = defaultdict(list)
    for row, (a, b, c) in enumerate(triangles.tolist()):
        for u, v in ((a, b), (b, c), (c, a)):
            edges[min(u, v), max(u, v)].append((row, u, v))
    return edges


def _skin_neighbours(edges):
    adjacent = defaultdict(set)
    for rows in edges.values():
        if len(rows) != 2:
            continue
        (a, u, v), (b, x, y) = rows
        if a == b or u != y or v != x or u == v:
            continue
        adjacent[a].add(b)
        adjacent[b].add(a)
    return adjacent


def _component(seed, adjacent, permitted):
    visited = {seed}
    queue = deque(visited)
    while queue:
        for face in adjacent[queue.popleft()]:
            if permitted[face] and face not in visited:
                visited.add(face)
                queue.append(face)
    return visited


def _eye_frame(points):
    origin, temple = points
    axis = temple - origin
    width = float(np.linalg.norm(axis))
    _need(width > 0 and abs(axis[0]) > 2 * abs(axis[1]), "eye_corner_axis_unverified")
    horizontal = axis / width
    down = np.array([-horizontal[1], horizontal[0]]) * np.sign(horizontal[0])
    return origin, horizontal, down, width


def _map_pixel(source, destination, point):
    a, x, y, width = _eye_frame(source)
    b, u, v, dst_width = _eye_frame(destination)
    delta = point - a
    return b + (delta @ x / width * dst_width) * u + (delta @ y) * v


def _pair(value):
    point = np.asarray(value, dtype=np.float64)
    _need(point.shape == (2,) and np.isfinite(point).all(), "registration_landmark_invalid")
    return point


class _Budget:
    def __init__(self, deadline_ns):
        self.deadline_ns = deadline_ns
        self.box_rows = 0
        self.face_rows = 0
        self.nasal_half_wall_ns = 0
        self.nasal_half_extra_witnesses = 0

    def guard(self, box_rows=0, face_rows=0):
        self.check_deadline()
        if self.box_rows + box_rows > _MAX_RAY_BOX_ROWS or self.face_rows + face_rows > _MAX_RAY_FACE_ROWS:
            raise _Unknown("opposite_eye_ray_work_limit")
        self.box_rows += box_rows
        self.face_rows += face_rows

    def check_deadline(self):
        if perf_counter_ns() >= self.deadline_ns:
            raise _Unknown("opposite_eye_deadline")


class _Frame:
    def __init__(self, proof, reference):
        camera = reference["camera"]
        self.matrix = np.asarray(camera["world_camera"], dtype=np.float64)
        self.resolution = _pair(camera["resolution"])
        self.scale = float(camera["scale"])
        _need(self.matrix.shape == (4, 4) and np.isfinite(self.matrix).all()
              and np.all(self.resolution > 1) and self.resolution[0] == self.resolution[1]
              and np.isfinite(self.scale) and self.scale > 0, "registered_front_camera_invalid")
        self.factor = self.resolution[0] / self.scale
        self.outward = _unit(proof["view_direction_outward"])
        _need(np.allclose(self.outward, _unit(self.matrix[:3, 2]), atol=2e-6, rtol=0),
              "registered_front_camera_does_not_match_source")
        self.right = _unit(np.cross(self.matrix[:3, 1], self.outward))
        self.up = _unit(np.cross(self.outward, self.right))
        self.basis = np.column_stack((self.right, self.up, self.outward))
        self.target = np.asarray(proof["point_world"], dtype=np.float64)
        _need(self.target.shape == (3,) and np.isfinite(self.target).all(), "registered_target_anchor_invalid")
        self.target_pixel = self.pixels(self.target)
        self.pixel = {}
        self.radius = {}
        for side in _SIDES:
            rows = reference["anchors"][side]
            self.pixel[side] = np.stack([_pair(rows[name]["pixel"]) for name in ("nasal", "temporal")])
            self.radius[side] = np.stack([_pair(rows[name]["uncertainty_px"]) for name in ("nasal", "temporal")])
            _need(np.all(self.radius[side] >= 0) and np.max(self.radius[side]) <= 16,
                  "registration_anchor_uncertainty_invalid")
        _need(self.pixel["target"][1, 0] > self.pixel["target"][0, 0]
              and self.pixel["reference"][1, 0] < self.pixel["reference"][0, 0],
              "registration_eye_sides_mixed")
        self.ref_pixel = self.map(self.target_pixel)
        self.anchors = {"reference": self.point(self.ref_pixel), "target": self.target}
        self.rim = reference["holdout_lower_rim"]
        _need(len(self.rim) == 3, "registration_lower_lid_holdout_invalid")
        self.residuals = [float(np.linalg.norm(self.map(_pair(row["target"])) - _pair(row["reference"])))
                          for row in self.rim]
        _need(max(self.residuals) <= _HOLDOUT_MAX_PX, "registration_lower_lid_holdout_exceeded")
        signing = {"reference": -1., "target": 1.}
        self.toward_temple = {side: self.right * signing[side] for side in _SIDES}
        self.angle = {}
        for side in _SIDES:
            view = _unit(reference["angle_world"][side])
            _need(float(view @ self.outward) > .6
                  and float(view @ self.toward_temple[side]) > .1, "registered_angle_does_not_face_eye")
            right = _unit(np.cross(self.up, view))
            self.angle[side] = np.column_stack((right, _unit(np.cross(view, right)), view))

    def pixels(self, world):
        uv = (np.asarray(world) - self.matrix[:3, 3]) @ self.matrix[:3, :2]
        return self.resolution / 2 + uv * self.factor * [1, -1]

    def point(self, pixel):
        offset = (_pair(pixel) - self.resolution / 2) / self.factor * [1, -1]
        return self.matrix[:3, 3] + self.matrix[:3, :2] @ offset

    def map(self, point):
        return _map_pixel(self.pixel["target"], self.pixel["reference"], point)

    def below_rim(self, world, scale_mm):
        frame = np.asarray(sorted([*map(tuple, self.pixel["reference"]),
                                  *[tuple(_pair(row["reference"])) for row in self.rim]]))
        projection = self.pixels(world)
        rim_y = np.interp(projection[:, 0], frame[:, 0], frame[:, 1])
        return projection[:, 1] >= rim_y + _RIM_CLEARANCE_MM / scale_mm * self.factor

    def variants(self):
        anchor = np.concatenate([self.pixel[side].ravel() for side in _SIDES])
        radius = np.concatenate([self.radius[side].ravel() for side in _SIDES])
        mapped = [_map_pixel(target, ref, self.target_pixel)
                  for signs in product((-1, 1), repeat=8)
                  for ref, target in [(anchor + radius * signs).reshape(2, 2, 2)]]
        rows = np.asarray(mapped)
        bounds = np.linspace(rows.min(axis=0), rows.max(axis=0), 5)
        return [*mapped, *map(np.asarray, product(bounds[:, 0], bounds[:, 1]))]


def _source(face, triangles, polygons, materials, barycentric=None):
    return {"source_triangle": int(face), "source_polygon": int(polygons[face]),
            "source_vertices": triangles[face].tolist(), "material_slot": int(materials[face]),
            **({"barycentric": list(map(float, barycentric))} if barycentric is not None else {})}


def _masks(world, triangles, polygons, material_slots, proof, reference, frame, allowed, hard, scale_mm):
    first = reference["reference_coarse_triangle"]
    center = reference["reference_registered_triangle"]
    target = proof["source_triangle"]
    slots = reference["reference_material_slot"], reference["target_material_slot"]
    _need(all(type(row) is int and 0 <= row < len(triangles) for row in (first, center, target))
          and (material_slots[first], material_slots[center], material_slots[target])
          == (slots[0], slots[0], slots[1]), "native_registered_skin_material_mismatch")
    _need(triangles[target].tolist() == proof["source_vertices"]
          and int(polygons[target]) == proof["source_polygon"], "native_registered_target_mapping_mismatch")
    path = reference["native_skin_path"]
    _need(1 < len(path) <= 192 and path[0] == first and path[-1] == target and len(set(path)) == len(path)
          and all(type(i) is int and 0 <= i < len(triangles) and material_slots[i] in slots for i in path),
          "registered_same_skin_path_unverified")
    adjacent = _skin_neighbours(_edge_index(triangles))
    _need(all(b in adjacent[a] for a, b in zip(path, path[1:])), "registered_same_skin_path_disconnected")
    ref_slot = material_slots == slots[0]
    component = _component(first, adjacent, ref_slot)
    _need(center in component, "registered_reference_leaves_skin_component")
    ref_mask = np.zeros(len(triangles), dtype=bool)
    ref_mask[list(component)] = True
    ref_mask &= frame.below_rim(world, scale_mm)[triangles].all(axis=1)
    target_mask = allowed[triangles].all(axis=1) & ~hard[triangles].any(axis=1) & (material_slots == slots[1])
    _need(ref_mask[center] and target_mask[target], "registered_center_outside_skin_scope")
    return {"reference": ref_mask, "target": target_mask}, adjacent



class _SceneRays:
    def __init__(self, blocks, basis, adjacent, budget, scale_mm):
        self.basis = basis
        self.adjacent = adjacent
        self.budget = budget
        self.separation = _FIRST_LAYER_MM / scale_mm
        self.surfaces = []
        for owner, (world, triangles, _) in blocks:
            budget.guard()
            xyz = (world @ basis)[triangles]
            self.surfaces.append((owner, xyz, xyz[:, :, :2].min(axis=1), xyz[:, :, :2].max(axis=1)))

    def trace(self, world, allowed):
        if not len(world):
            return []
        pixels = (np.asarray(world) @ self.basis)[:, :2]
        lo, hi = pixels.min(axis=0), pixels.max(axis=0)
        eps = 2.e-11
        candidates = []
        for owner, xyz, low, high in self.surfaces:
            self.budget.guard(box_rows=len(xyz))
            rows = np.flatnonzero(((hi + eps >= low) & (lo - eps <= high)).all(axis=1))
            candidates.append((owner, rows, xyz[rows], low[rows], high[rows]))
        return [self._trace(uv, allowed, candidates) for uv in pixels]

    def _trace(self, uv, allowed, candidates):
        hits = []
        for owner, rows, xyz, low, high in candidates:
            self.budget.guard(box_rows=len(rows))
            keep = np.flatnonzero(((uv + 2.e-11 >= low) & (uv - 2.e-11 <= high)).all(axis=1))
            if not len(keep):
                continue
            self.budget.guard(face_rows=len(keep))
            a, b, c = xyz[keep].transpose(1, 0, 2)
            u, v = (b - a)[:, :2], (c - a)[:, :2]
            delta = uv - a[:, :2]
            det = u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0]
            if np.any(np.abs(det) <= 1.e-17):
                return None, "edge_on_first_layer_unverified"
            w1 = (delta[:, 0] * v[:, 1] - delta[:, 1] * v[:, 0]) / det
            w2 = (u[:, 0] * delta[:, 1] - u[:, 1] * delta[:, 0]) / det
            weights = np.column_stack((1 - w1 - w2, w1, w2))
            for i in np.flatnonzero((weights >= -2.e-9).all(axis=1)):
                face = int(rows[keep[i]])
                depth = float(weights[i] @ xyz[keep[i], :, 2])
                hits.append((depth, owner, face, weights[i]))
        if not hits:
            return None, "first_layer_not_covered"
        hits.sort(key=lambda row: (-row[0], row[1] is not None, row[2]))
        height, owner, face, weights = hits[0]
        if owner is not None:
            return None, "foreign_first_layer"
        if not allowed[face]:
            return None, "unverified_or_protected_first_skin"
        for depth, contender, other, _ in hits[1:]:
            if height - depth > self.separation:
                break
            if (contender is None and allowed[other] and other in self.adjacent[face]
                    and abs(height - depth) <= _COINCIDENT_DEPTH_TOLERANCE):
                continue
            return None, "first_layer_depth_ambiguous"
        return (face, weights, np.r_[uv, height] @ self.basis.T), None


def _confirmed(points, first, angle, allowed, adjacent, scale_mm, *, polygons):
    front = first.trace(points, allowed)
    visible = [hit[2] for hit, _ in front if hit is not None]
    off_axis = iter(angle.trace(visible, allowed))
    result = []
    for hit, error in front:
        if error:
            result.append((None, error))
            continue
        against, issue = next(off_axis)
        if issue:
            result.append((None, "angle_" + issue))
            continue
        a, _, p = hit
        b, _, q = against
        if ((a != b and b not in adjacent[a] and polygons[a] != polygons[b])
                or np.linalg.norm(p - q) * scale_mm > _ANGLE_TOLERANCE_MM):
            result.append((None, "angle_native_point_mismatch"))
            continue
        result.append((hit, None))
    return result


def _fraction_row(row):
    return tuple(Fraction(float(x)) for x in row)


def _nasal_maximum(profile, resolution):
    """Classify the maximum of a closed piecewise-linear half section."""
    height = max(height for _, height in profile)
    highest = [index for index, (_, level) in enumerate(profile) if level == height]
    index = highest[-1]
    offset = profile[index][0]
    if len(highest) > 1:
        start = index
        while start > 0 and profile[start - 1][1] == height:
            start -= 1
        return offset, height, "multiple", profile[start][0], ()
    if index == 0:
        return offset, height, "nasal_boundary", offset, ()
    if index == len(profile) - 1:
        return offset, height, "center_boundary", offset, ()
    # The unique exact interior maximum has two lower adjacent knots. Find
    # a position on each side where the drop also exceeds reading resolution.
    flanks = tuple(next((row for row in rows if height - row[1] > resolution), None)
                   for rows in (reversed(profile[:index]), iter(profile[index + 1:])))
    return offset, height, "interior", offset, flanks


def _nasal_evidence(intervals, half, scale, origin, along, first, angle, mask, adjacent,
                    polygons, materials, triangles, known, budget):
    start = perf_counter_ns()
    try:
        depth_start = intervals[0][2].depth(-half)
        depth_end = intervals[-1][2].depth(half)
        profile = []
        faces = {}
        for left, right, span in intervals:
            if right > 0:
                break
            for position in (left, right):
                if position in faces:
                    continue
                chord = depth_start + (depth_end - depth_start) * (position + half) / (2 * half)
                profile.append((position, (span.depth(position) - chord) * scale))
                faces[position] = span.face
        offset, height, location, range_start, flanks = _nasal_maximum(profile, Fraction(str(_NUMERIC_MM)))
        positions = dict.fromkeys((offset, range_start, *(row[0] for row in flanks if row is not None)))
        pending = [point for point in positions if point not in known]
        witnesses = {point: known[point] for point in positions if point in known}
        if pending:
            budget.nasal_half_extra_witnesses += len(pending)
            probes = _confirmed([origin + float(point) * along for point in pending], first, angle,
                                mask, adjacent, float(scale), polygons=polygons)
            for point, (hit, issue) in zip(pending, probes, strict=True):
                expected = faces[point]
                if hit is not None and hit[0] != expected and hit[0] not in adjacent[expected]:
                    hit, issue = None, "front_native_span_mismatch"
                witnesses[point] = hit, issue

        def reading(point, level):
            face, weights, _ = witnesses[point][0]
            return {"offset_from_center_mm": float(point * scale),
                    "toward_nose_mm": float(-point * scale),
                    "outward_above_own_chord_mm": float(level),
                    "source": _source(face, triangles, polygons, materials, weights)}

        crest = {"status": "unknown", "reason": f"maximum_at_{location}"}
        missing = witnesses[offset][1] or witnesses[range_start][1]
        if missing:
            return {"status": "unknown", "reason": missing}, {"status": "unknown", "reason": missing}
        maximum = {"status": "measured", "location": location, "unique": location != "multiple",
                   **reading(offset, height)}
        if location == "multiple":
            crest["reason"] = "non_unique_maximum"
            if range_start != offset:
                maximum["equal_height_range_toward_nose_mm"] = [float(-offset * scale), float(-range_start * scale)]
                maximum["range_start_source"] = reading(range_start, height)["source"]
        if location == "interior":
            missing_flank = next((witnesses[row[0]][1] for row in flanks
                                  if row is not None and witnesses[row[0]][1]), None)
            if missing_flank or any(row is None for row in flanks):
                crest["reason"] = missing_flank or "two_flank_drops_above_resolution_unverified"
            else:
                crest = {"status": "measured", **reading(offset, height),
                         "flanks": {name: {**reading(point, level), "drop_mm": float(height - level)}
                                    for name, (point, level) in zip(("toward_nose", "toward_center"), flanks,
                                                                     strict=True)}}
        return maximum, crest
    finally:
        budget.nasal_half_wall_ns += perf_counter_ns() - start


def _section_result(blocks, mask, frame, side, seed, first, angle, adjacent, scale_mm, polygons, materials, budget):
    origin = frame.anchors[side]
    along = frame.toward_temple[side]
    basis = _dual(along, frame.up, frame.outward)
    scale = Fraction(str(scale_mm))
    half = Fraction(str(_SECTION_WIDTH_MM / 2)) / scale
    epsilon = Fraction(str(_FIRST_LAYER_MM)) / scale
    # The proof covers the entire front first-hit line. Angled validation
    # independently rechecks each proven span midpoint and the three anchors.
    budget.guard()
    report, intervals = _section(blocks, mask, basis, _fraction_row(origin), half, frame.outward,
                                 scale, epsilon, seed)
    budget.guard()
    evidence = []
    for left, right, span in intervals:
        midpoint = (left + right) / 2
        evidence.append((midpoint, span.face))
    for offset, mark in zip((-half, Fraction(0), half), report["landmarks"], strict=True):
        evidence.append((offset, mark["source_triangle"]))
    traced = _confirmed([origin + float(offset) * along for offset, _ in evidence], first, angle,
                        mask, adjacent, scale_mm, polygons=polygons)
    for (offset, expected), (hit, issue) in zip(evidence, traced, strict=True):
        if issue or hit[0] != expected and hit[0] not in adjacent[expected]:
            raise _Unknown(issue or "front_native_span_mismatch", at_mm=float(offset * scale),
                           source_triangle=expected)
    known = {offset: row for (offset, _), row in zip(evidence, traced, strict=True)}
    maximum, crest = _nasal_evidence(intervals, half, scale, origin, along, first, angle, mask, adjacent,
                                    polygons, materials, blocks[0][1][1], known, budget)
    mid = report["landmarks"][1]
    return {"status": "measured", "center_sag_mm": report["center_sag_mm"],
            "center_source": _source(seed, blocks[0][1][1], polygons, materials, mid["barycentric"]),
            "lowest_relative_height_mm": report["lowest_relative_height_mm"],
            "lowest_offset_toward_temple_mm": report["lowest_offset_mm"],
            "first_surface_intervals": report["verified_full_intervals"],
            "first_surface_native_faces": report["continuous_native_face_path"],
            "separate_angle_witnesses": len(traced), "nasal_crest": crest, "nasal_half_maximum": maximum}


def _patch(masks, frame, first, angles, adjacent, scale_mm, polygons):
    u = np.linspace(-_SECTION_WIDTH_MM / 2, _SECTION_WIDTH_MM / 2, round(_SECTION_WIDTH_MM / _STEP_MM) + 1)
    v = np.linspace(-_PATCH_HEIGHT_MM / 2, _PATCH_HEIGHT_MM / 2, round(_PATCH_HEIGHT_MM / _STEP_MM) + 1)
    reasons = {}
    effective = []
    for side in _SIDES:
        points = [frame.anchors[side] + (x * frame.toward_temple[side] + y * frame.up) / scale_mm
                  for y in v for x in u]
        visits = _confirmed(points, first, angles[side], masks[side], adjacent, scale_mm, polygons=polygons)
        ok = np.asarray([hit is not None for hit, _ in visits]).reshape(len(v), len(u))
        reasons[side] = dict(Counter(issue if issue else "measured" for _, issue in visits))
        # Signed shape is undefined when either row chord endpoint is unknown.
        effective.append(ok & ok[:, :1] & ok[:, -1:])
    common = effective[0] & effective[1]
    count = int(common.sum())
    coverage = count / common.size
    enough = coverage >= _COVERAGE_MIN
    rows = []
    for height, valid in zip(v, common, strict=True):
        changes = np.flatnonzero(np.diff(np.r_[False, valid, False]))
        spans = [[float(u[lo]), float(u[hi - 1])] for lo, hi in zip(changes[::2], changes[1::2], strict=True)]
        rows.append([float(height), int(valid.sum()), spans])
    return {"status": "covered_samples" if enough else "unknown", "width_mm": _SECTION_WIDTH_MM,
            "height_mm": _PATCH_HEIGHT_MM, "sample_step_mm": _STEP_MM, "valid": count, "total": common.size,
            "coverage": coverage, "required_minimum": _COVERAGE_MIN, "side_sample_outcomes": reasons,
            "row_units": "up_mm, valid_sample_count, inclusive_toward_temple_mm_sample_runs",
            "paired_valid_rows": rows,
            "reason": "sampled_grid_only" if enough else "insufficient_common_coverage"}


def _uncertainty(frame, first, angle, ref_allowed, adjacent, polygons, scale_mm, target_sag, budget):
    positions = [frame.point(pixel) for pixel in frame.variants()]
    span = (_SECTION_WIDTH_MM / 2) / scale_mm
    queries = [point + delta * frame.right for point in positions for delta in (-span, 0., span)]
    trials = _confirmed(queries, first, angle, ref_allowed, adjacent, scale_mm, polygons=polygons)
    measured = []
    for at in range(0, len(trials), 3):
        a, b, c = [hit for hit, _ in trials[at:at + 3]]
        if any(row is None for row in (a, b, c)):
            continue
        sag = float(((a[2] + c[2]) / 2 - b[2]) @ frame.outward * scale_mm)
        measured.append(sag)
    budget.guard()
    complete = len(measured) == len(positions)
    evidence = {"status": "sampled" if complete else "unknown", "tested": len(positions),
                "qualified": len(measured), "numeric_resolution_mm": _NUMERIC_MM,
                "landmark_source": "fixed_canthi_with_held_out_lower_rim",
                "method": "current_geometry_at_256_corner_combinations_plus_25_window_positions"}
    if complete:
        evidence["target_excess_sag_sampled_mm"] = [target_sag - max(measured) - _NUMERIC_MM,
                                                     target_sag - min(measured) + _NUMERIC_MM]
    else:
        evidence["reason"] = "reference_not_visible_at_all_mark_variants"
    return evidence



def unknown(reason, *, binding=None):
    return {"status": "unknown", "reason": reason, "writes": 0, "requests_further_edit": False,
            **({"binding": binding} if binding is not None else {})}


def measure(endpoint, registration, reference, *, allowed_vertices, protected_vertices, deadline_ns, binding=None):
    """Measure the currently evaluated skin on a pre-registered same-face read."""
    started = perf_counter_ns()
    budget = _Budget(deadline_ns)
    try:
        budget.guard()
        subject = endpoint["subject"]
        blocks = [(None, _block(subject, material=True)),
                  *[(name, _block(data)) for name, data in endpoint["occluders"].items()]]
        world, triangles, material_slots = blocks[0][1]
        polygons = np.asarray(subject["polygons"])
        allowed, hard = np.asarray(allowed_vertices), np.asarray(protected_vertices)
        _need(polygons.shape == (len(triangles),) and polygons.dtype.kind in "iu"
              and all(mask.shape == (len(world),) and mask.dtype == np.dtype(bool) for mask in (allowed, hard))
              and all(type(owner) is str and owner for owner in endpoint["occluders"]),
              "native_skin_scope_unverified")
        scale_mm = float(registration["units_m"]) * 1000
        _need(np.isfinite(scale_mm) and scale_mm > 0 and float(reference["units_m"]) * 1000 == scale_mm,
              "native_registration_units_mismatch")
        _need(reference["target_registered_triangle"] == registration["source_triangle"],
              "native_registration_subject_mismatch")
        frame = _Frame(registration, reference)
        masks, adjacent = _masks(world, triangles, polygons, material_slots, registration, reference,
                                 frame, allowed, hard, scale_mm)
        budget.guard()
        first = _SceneRays(blocks, frame.basis, adjacent, budget, scale_mm)
        angles = {side: _SceneRays(blocks, frame.angle[side], adjacent, budget, scale_mm) for side in _SIDES}
        seeds = {"reference": reference["reference_registered_triangle"], "target": registration["source_triangle"]}
        coarse = reference["reference_coarse_triangle"]
        coarse_source = _source(coarse, triangles, polygons, material_slots)
        coarse_pixel = _pair(reference["reference_coarse_pixel"])
        coarse_hit, coarse_reason = first.trace([frame.point(coarse_pixel + .5)], masks["reference"])[0]
        coarse_source["registered_search_pixel"] = coarse_pixel.tolist()
        coarse_source["live_first_surface"] = ("verified" if coarse_hit is not None and coarse_hit[0] == coarse
                                                else coarse_reason or "coarse_locator_face_changed")
        sections = {}
        for side in _SIDES:
            try:
                sections[side] = _section_result(blocks, masks[side], frame, side, seeds[side], first, angles[side],
                                                 adjacent, scale_mm, polygons, material_slots, budget)
            except _Unknown as error:
                sections[side] = {"status": "unknown", "reason": str(error), **error.details}
        patch = {}
        uncertainty = {}
        if all(sections[side]["status"] == "measured" for side in _SIDES):
            target_sag = sections["target"]["center_sag_mm"]
            excess = target_sag - sections["reference"]["center_sag_mm"]
            section = {"status": "measured", "target_excess_sag_mm": excess, **sections}
        else:
            section = {"status": "unknown", "reason": "one_or_both_registered_sections_unverified", **sections}
        section.update(width_mm=_SECTION_WIDTH_MM, numeric_resolution_mm=_NUMERIC_MM,
                       meaning="Positive sag is inward relative to that eye's own endpoint chord.",
                       nasal_half_meaning=("Each maximum includes the nasal endpoint and center of the same full chord. "
                                           "nasal_crest verifies whether that maximum is an interior peak. "
                                           "Flanks follow the continuously verified front section with separate angled witnesses."))
        try:
            patch = _patch(masks, frame, first, angles, adjacent, scale_mm, polygons)
        except _Unknown as error:
            patch = {"status": "unknown", "reason": str(error)}
        if section["status"] == "measured":
            try:
                uncertainty = _uncertainty(frame, first, angles["reference"], masks["reference"], adjacent,
                                           polygons, scale_mm, section["target"]["center_sag_mm"], budget)
            except _Unknown as error:
                uncertainty = {"status": "unknown", "reason": str(error)}
        else:
            uncertainty = {"status": "unknown", "reason": "bilateral_section_unverified"}
        budget.check_deadline()
        result = {"status": section["status"], "section": section, "patch": patch, "registration_uncertainty": uncertainty,
                  "registration": {"reference_id": reference["reference_id"],
                                   "reference_coarse_locator": coarse_source,
                                   "reference_registered_center_pixel": frame.ref_pixel.tolist(),
                                   "target_registered_center_pixel": frame.target_pixel.tolist(),
                                   "same_native_skin_path_faces": len(reference["native_skin_path"]),
                                   "held_out_lower_rim_residuals_px": frame.residuals,
                                   "reference_role": "read_only_comparable_local_skin"},
                  "writes": 0, "requests_further_edit": False}
        if binding is not None:
            result["binding"] = binding
    except (ArithmeticError, IndexError, KeyError, TypeError, ValueError) as error:
        result = unknown(str(error)[:160], binding=binding)
    return {**result, "wall_ns": perf_counter_ns() - started,
            "work": {"ray_box_rows": budget.box_rows, "ray_candidate_faces": budget.face_rows,
                     "nasal_half_wall_ns": budget.nasal_half_wall_ns,
                     "nasal_half_extra_witnesses": budget.nasal_half_extra_witnesses}}

