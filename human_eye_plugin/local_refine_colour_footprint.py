"""Closed single-level texel support, registered photo bounds and native visibility."""

from bisect import bisect_left, bisect_right
from collections import defaultdict
from fractions import Fraction as Q
from hashlib import sha256
from math import ceil, floor, inf, nextafter
from time import perf_counter_ns

import numpy as np

from . import local_refine_contact as contact
from . import local_refine_occlusion as occlusion


exact = contact.exact
_XY = (0, 1)
_UV_GUARD = Q(1, 1 << 20)
_PHOTO_GUARD = Q(1, 1_000_000)
_MAX_FOOTPRINTS = 180_000
_MAX_SELECTED = 12_000
_SIMPLEX = ((Q(1), Q(0), Q(0)), (Q(0), Q(1), Q(0)), (Q(0), Q(0), Q(1)))


def linear_taps(uv, width, height):
    """Nonzero CLIP taps, addressed in native bottom-up order. No edge renormalisation."""
    u, v = float(uv[0]) * width - .5, float(uv[1]) * height - .5
    x, y = floor(u), floor(v)
    return {(j, i): (1 - abs(u-i)) * (1 - abs(v-j))
            for j in (y, y+1) for i in (x, x+1)
            if 0 <= i < width and 0 <= j < height and abs(u-i) < 1 and abs(v-j) < 1}


def _rational(values):
    return tuple(Q(float(x)) for x in values)


def _clip(polygon, signed):
    """Intersect an ordered convex polygon with one closed exact half-space."""
    if not polygon:
        return []
    out = []
    previous = polygon[-1]
    old = signed(previous)
    for point in polygon:
        new = signed(point)
        if (new >= 0) != (old >= 0):
            out.append(exact.add(previous, exact.mul(exact.sub(point, previous), old / (old - new))))
        if new >= 0:
            out.append(point)
        previous, old = point, new
    return list(dict.fromkeys(out))


def _area(polygon):
    if len(polygon) < 3:
        return Q(0)
    return sum(a[0] * b[1] - a[1] * b[0] for a, b in zip(polygon, (*polygon[1:], polygon[0]), strict=True))


def _rect(polygon, low, high):
    for k in _XY:
        polygon = _clip(polygon, lambda p: p[k] - low[k])
        polygon = _clip(polygon, lambda p: high[k] - p[k])
    return polygon


def _face_weights(uv, x, y, guard):
    # Keep the material point's original face weights throughout clipping.
    # A UV-degenerate face may still carry color on positive surface area.
    source = [(*uv_point, *weights) for uv_point, weights in zip(uv, _SIMPLEX, strict=True)]
    return _rect(source, (x - guard[0], y - guard[1]), (x + 1 + guard[0], y + 1 + guard[1]))


def _interpolate(triangle, weights):
    return tuple(exact.dot(column, weights) for column in zip(*triangle, strict=True))


class _Camera:
    def __init__(self, camera):
        self.position = _rational(camera.position)
        self.right = _rational(camera.right)
        self.up = _rational(camera.up)
        self.back = _rational(camera.back)
        self.size = Q(int(camera.size))
        self.step = Q(float(camera.world_per_pixel))
        basis = np.asarray([camera.right, camera.up, camera.back], dtype=np.float64)
        if (self.size <= 0 or self.step <= 0 or np.max(np.abs(basis @ basis.T - np.eye(3))) > 1e-5
                or np.linalg.det(basis) <= 0.):
            raise ValueError("registered_parallel_camera_unverified")

    def pixels(self, point):
        offset = exact.sub(point, self.position)
        return (exact.dot(offset, self.right) / self.step + self.size / 2,
                self.size / 2 - exact.dot(offset, self.up) / self.step)


def _inside(polygon, low, high, guard):
    return all(low[axis] + guard < point[axis] < high[axis] - guard
               for point in polygon for axis in _XY)


def _usage(face, polygon, cameras, main, low, high, writable, world, photo_guard):
    weights = [row[2:] for row in polygon]
    triangle = world.triangle("subject", face)
    points = [_interpolate(triangle, bary) for bary in weights]
    by_view = {name: [camera.pixels(point) for point in points] for name, camera in cameras.items()}
    on_selection = bool(_area(_rect(by_view[main], low, high)))
    if not writable:
        return None, False, "shared_with_unpermitted_face"
    if not _area(polygon):
        return None, on_selection, "degenerate_or_boundary_only_uv_overlap"
    selected = by_view[main]
    if not _inside(selected, low, high, _PHOTO_GUARD):
        return None, on_selection, "footprint_crosses_selection_edge" if on_selection else "footprint_outside_selection"
    if not _inside(selected, low, high, photo_guard):
        return None, on_selection, "footprint_within_render_filter_margin"
    normal = exact.normal(triangle)
    for name, projected in by_view.items():
        camera = cameras[name]
        if not _area(projected) or exact.dot(normal, camera.back) <= 0:
            return None, on_selection, "footprint_not_front_facing_in_both_views"
        if not _inside(projected, (0, 0), (camera.size, camera.size), photo_guard):
            return None, on_selection, "footprint_outside_registered_photo"
    interior = tuple(sum(row[i] for row in weights) / len(weights) for i in range(3))
    ray = _interpolate(triangle, interior)
    return {"face": face, "barycentric": weights, "world_exact": points, "ray_barycentric": interior,
            "ray_world": list(map(float, ray)),
            "pixels": {name: list(map(float, camera.pixels(ray))) for name, camera in cameras.items()}}, on_selection, None


def _bounds(rows, uv_scaled, loops, guard, checkpoint, envelope):
    # Visit every material user in source order, including distant and
    # unauthorized users. Reject only strict separation of closed bounds.
    lo, hi = envelope
    margin = np.asarray(guard, dtype=np.float64)
    for start in range(0, len(rows), 8192):
        checkpoint()
        block = rows[start:start + 8192]
        triangle_uv = uv_scaled[loops[block]]
        minima = np.nextafter(triangle_uv.min(axis=1) - margin, -inf)
        maxima = np.nextafter(triangle_uv.max(axis=1) + margin, inf)
        take = np.flatnonzero(((maxima >= lo) & (minima <= hi)).all(axis=1))
        for index in take:
            yield block[index], minima[index], maxima[index]


def _selection(current, changed_mask, using_faces, writable_faces, cameras, main_view, low, high, checkpoint, photo_guard):
    began = perf_counter_ns()
    if (changed_mask.ndim != 2 or changed_mask.dtype != np.bool_ or not changed_mask.size
            or max(changed_mask.shape) > 4096 or len(current["faces"]) > 300_000
            or len(cameras) != 2 or main_view not in cameras):
        raise ValueError("texel_image_or_registered_views_unverified")
    mesh = {"points": np.asarray(current["points"], dtype=np.float64), "triangles": current["faces"], "matrix": current["world"]}
    uv = current["uv"]
    loops = current["loops"]
    if (uv.ndim != 2 or uv.shape[1] != 2 or loops.shape != mesh["triangles"].shape or loops.shape[1] != 3
            or not (np.isfinite(uv).all() and (uv >= 0.).all() and (uv <= 1.).all())
            or not np.array_equal(uv.astype(np.float32).astype(np.float64), uv)):
        raise ValueError("nearest_clip_native_uv_unverified")
    rows = sorted(set(map(int, using_faces)))
    writable = set(map(int, writable_faces))
    if rows and (rows[0] < 0 or rows[-1] >= len(loops)) or writable and (min(writable) < 0 or max(writable) >= len(loops)):
        raise ValueError("texture_usage_face_ownership_unverified")
    projections = {name: _Camera(camera) for name, camera in cameras.items()}
    low, high = _rational(low), _rational(high)
    if len(low) != 2 or len(high) != 2 or any(not 0 <= a < b <= projections[main_view].size for a, b in zip(low, high, strict=True)):
        raise ValueError("selected_photo_rectangle_unverified")
    height, width = changed_mask.shape
    mode = current.get("texel_interpolation", "Closest")
    if mode not in {"Closest", "Linear"}:
        raise ValueError("texel_filter_support_unverified")
    # The clipper starts with [x,x+1] in edge coordinates. A linear tap
    # at x+.5 contributes out to x-.5 and x+1.5. Expand BOTH the broad
    # bounds and the exact clip, including users outside the editable set.
    extra = Q(1, 2) if mode == "Linear" else Q(0)
    guard = (width * _UV_GUARD + extra, height * _UV_GUARD + extra)
    uv_scaled = uv.astype(np.float64) * (width, height)
    touched = defaultdict(list)
    rejected = {}
    associated = set()
    # Keep only occupied row labels and the overall extent here. Lazily
    # indexing touched rows bounds all cached column addresses to 32 MiB.
    differences = {}
    ys = np.flatnonzero(changed_mask.any(axis=1)).tolist()
    xs_all = np.flatnonzero(changed_mask.any(axis=0))
    envelope = ((int(xs_all[0]), ys[0]), (int(xs_all[-1]) + 1, ys[-1] + 1)) if ys else ((0, 0), (0, 0))
    world = contact._World({"subject": mesh})
    tests = clips = indexed = exact_ns = 0
    dense = len(loops) > 60_000 or max(changed_mask.shape) > 2048
    candidate_sha, clipped_sha = sha256(), sha256()
    # Scaled binary32 UVs and the dyadic guard are exact in binary64. Direct
    # the broad bounds outwards before filtering candidate integer cell edges.
    for face, subtotal_low, subtotal_high in _bounds(rows, uv_scaled, loops, guard, checkpoint, envelope):
        checkpoint()
        indexed += 1
        x0, y0 = (ceil(float(q)) - 1 for q in subtotal_low)
        x1, y1 = (floor(float(q)) for q in subtotal_high)
        near_y = ys[bisect_left(ys, y0):bisect_right(ys, y1)]
        triangle = None
        for y in near_y:
            if y not in differences:
                differences[y] = np.flatnonzero(changed_mask[y]).astype(np.uint16)
            xs = differences[y]
            for column in xs[bisect_left(xs, x0):bisect_right(xs, x1)]:
                x = int(column)
                tests += 1
                if tests > _MAX_FOOTPRINTS:
                    raise ValueError("selected_colour_footprint_budget")
                if tests % 128 == 0:
                    checkpoint()
                if dense:
                    line = f"{face},{y},{x}\n".encode("ascii")
                    candidate_sha.update(line)
                    started = perf_counter_ns()
                if triangle is None:
                    triangle = [_rational(row) for row in uv_scaled[loops[face]]]
                polygon = _face_weights(triangle, x, y, guard)
                if dense:
                    exact_ns += perf_counter_ns() - started
                if not polygon:
                    continue
                if dense:
                    clips += 1
                    clipped_sha.update(line)
                    for vertex in polygon:
                        clipped_sha.update((",".join(map(str, vertex[2:])) + "\n").encode("ascii"))
                    started = perf_counter_ns()
                key = (y, x)
                piece, overlaps, reason = _usage(face, polygon, projections, main_view, low, high, face in writable, world,
                                                 photo_guard)
                if piece is not None and extra:
                    # Prove visibility over the whole guarded piece. For the
                    # native rays choose a point strictly inside positive support.
                    inner = _face_weights(triangle, x, y, (extra, extra))
                    if not _area(inner):
                        reason = "linear_guard_only_tap_unverified"
                    else:
                        bary = tuple(sum(row[i] for row in inner) / len(inner) for i in (2, 3, 4))
                        point = _interpolate(world.triangle("subject", face), bary)
                        piece.update(ray_barycentric=bary, ray_world=list(map(float, point)),
                                     pixels={k: list(map(float, c.pixels(point))) for k, c in projections.items()})
                if dense:
                    exact_ns += perf_counter_ns() - started
                touched[key].append(face)
                if overlaps:
                    associated.add(key)
                if reason is not None:
                    rejection = rejected.setdefault(key, {"reason": reason, "face": face})
                    if reason == "shared_with_unpermitted_face":
                        rejection.update(reason=reason, face=face)
                elif piece is not None:
                    yield key, piece
    metrics = {}
    if dense:
        metrics["dense_scan"] = {"material_faces": len(rows), "envelope_faces": indexed, "clipped_parts": clips,
                                 "candidate_cell_face_tests": tests, "candidate_sha256": candidate_sha.hexdigest(),
                                 "clipped_sha256": clipped_sha.hexdigest(), "clip_and_project_ns": exact_ns,
                                 "index_and_accounting_ns": perf_counter_ns() - began - exact_ns}
    yield None, {**metrics, "associated": len(associated), "associated_keys": associated, "rejected": rejected,
                 "owner_rows": dict(touched), "unassigned": int(changed_mask.sum()) - len(touched),
                 "using_faces": len(rows), "candidate_cell_face_tests": tests, "uv_guard_normalized": float(_UV_GUARD),
                 "photo_border_guard_px": float(photo_guard), "complete": True}


def selection(current, changed_mask, using_faces, writable_faces, cameras, main_view, low, high,
              checkpoint=lambda: None, *, photo_guard=float(_PHOTO_GUARD)):
    """Collect exactly clipped uses of each differing texel within the selected photo."""
    try:
        qualified = defaultdict(list)
        photo_guard = Q(float(photo_guard))
        if not 0 < photo_guard <= 10:
            raise ValueError("photo_render_filter_bound_unverified")
        for key, detail in _selection(current, changed_mask, using_faces, writable_faces, cameras,
                                      main_view, low, high, checkpoint, photo_guard):
            if key is None:
                for rejected in detail["rejected"]:
                    qualified.pop(rejected, None)
                if len(qualified) > _MAX_SELECTED:
                    raise ValueError("selected_colour_texel_budget")
                return {**detail, "qualified": dict(qualified)}
            qualified[key].append(detail)
    except (ArithmeticError, ValueError) as exc:
        return {"complete": False, "reason": str(exc), "qualified": {}, "rejected": {}, "associated": 0,
                "associated_keys": set()}


def _projected_blockers(surfaces, view, subject, target_row, boxes, work, world, projected):
    lo, hi, depth_lo, _ = boxes[subject]
    floor_depth = nextafter(depth_lo[target_row] - nextafter(float(view.epsilon), inf), -inf)
    for identity, (a, b, _, high_depth) in boxes.items():
        work.box(len(a))
        if work.box_rows > occlusion.MAX_BOX_ROWS:
            raise ValueError("selected_colour_visibility_box_budget")
        keep = (high_depth >= floor_depth) & np.all((a <= hi[target_row]) & (b >= lo[target_row]), axis=1)
        if identity == subject:
            keep[target_row] = False
        for raw in np.flatnonzero(keep):
            row = int(raw)
            key = identity, row
            if key not in projected:
                projected[key] = tuple(view.project(point) for point in world.triangle(identity, row))
            yield key, projected[key], surfaces[identity]["triangles"][row].tolist()


def _screen_intersection(blocker, footprint, work):
    orientation = 1 if _area(footprint) > 0 else -1
    overlap = blocker
    for a, b in zip(footprint, (*footprint[1:], footprint[0]), strict=True):
        work.consume(1 + len(overlap), "colour_footprint_visibility_clip")
        overlap = _clip(overlap, lambda point: orientation * exact.orient(a, b, point, _XY))
        if not overlap:
            break
    return overlap


def _blocked_piece(subject, target, target_ids, determinant, footprint, blockers, view, work, checkpoint):
    if not _area(footprint) or any(not view.low <= p[2] <= view.high for p in footprint):
        return {"reason": "footprint_projection_or_ray_depth_unverified"}
    low = tuple(min(p[k] for p in footprint) for k in _XY)
    high = tuple(max(p[k] for p in footprint) for k in _XY)
    for (identity, row), blocker, ids, other_low, other_high in blockers:
        if any(low[k] > other_high[k] or high[k] < other_low[k] for k in _XY):
            continue
        checkpoint()
        work.pair()
        overlap = _screen_intersection(blocker, footprint, work)
        if not overlap:
            continue
        weights = [occlusion._weights(target, point, determinant) for point in overlap]
        gaps = [point[2] - occlusion._depth(target, bary) for point, bary in zip(overlap, weights, strict=True)]
        occlusion._check_bits(gaps)
        closer = max(gaps)
        if closer < -view.epsilon:
            continue
        area = bool(_area(overlap))
        if not area and occlusion._known_seam(subject, target_ids, identity, ids, blocker, weights, gaps):
            continue
        reason = "foreground_inside_texel_footprint" if area and closer > view.epsilon else "footprint_first_layer_ambiguous"
        return {"reason": reason, "blocker": identity, "blocker_triangle": row,
                "maximum_depth_difference": float(closer / view.step)}
    return None


def _visibility_view(surfaces, subject, candidates, camera, tolerance, reach, checkpoint):
    work = occlusion._Work(occlusion._Allowance())
    view = occlusion._View(camera.position.tolist(), (-camera.back).tolist(), reach, tolerance)
    world = contact._World(surfaces)
    boxes = {}
    for identity, surface in surfaces.items():
        checkpoint()
        boxes[identity] = view.boxes(surface, work)
    grouped = defaultdict(list)
    for key, pieces in candidates.items():
        for piece in pieces:
            grouped[piece["face"]].append((key, piece))
    rejected = {}
    projected = {}
    for face, pieces in grouped.items():
        checkpoint()
        actual = world.triangle(subject, face)
        target = tuple(view.project(point) for point in actual)
        determinant = exact.orient(*target, _XY)
        if not determinant:
            raise ValueError("texel_native_face_projection_unverified")
        target_ids = surfaces[subject]["triangles"][face].tolist()
        blockers = []
        for identity, blocker, ids in _projected_blockers(surfaces, view, subject, face, boxes, work, world, projected):
            low = tuple(min(point[k] for point in blocker) for k in _XY)
            high = tuple(max(point[k] for point in blocker) for k in _XY)
            blockers.append((identity, blocker, ids, low, high))
        for key, piece in pieces:
            if key in rejected:
                continue
            points = [_interpolate(actual, weights) for weights in piece["barycentric"]]
            if points != piece["world_exact"]:
                raise ValueError("texel_footprint_evaluated_position_changed")
            footprint = [view.project(point) for point in points]
            issue = _blocked_piece(subject, target, target_ids, determinant, footprint, blockers, view, work, checkpoint)
            if issue:
                rejected[key] = {**issue, "face": face}
    work.exact_vertices = len(world.cache)
    return rejected, {"candidate_parts": sum(map(len, grouped.values())), "work": work.receipt()}


def check_visibility(snapshot, subject, candidates, cameras, tolerance, checkpoint=lambda: None, *, reach=5.):
    """Prove every clipped polygon has no nearer evaluated layer in either photo."""
    try:
        surfaces = snapshot.get("meshes", {})
        if snapshot.get("issues") or snapshot.get("local_refine_capture_unknown") or subject not in surfaces or len(cameras) != 2:
            raise ValueError("texel_evaluated_scene_or_views_unverified")
        rejected, views = {}, {}
        for name, camera in cameras.items():
            result, diagnostic = _visibility_view(surfaces, subject, candidates, camera, tolerance, reach, checkpoint)
            views[name] = diagnostic
            for key, reason in result.items():
                rejected.setdefault(key, {**reason, "view": name})
        return {"complete": True, "clear": set(candidates) - set(rejected), "rejected": rejected, "views": views}
    except (ArithmeticError, ValueError) as exc:
        return {"complete": False, "reason": str(exc), "clear": set(), "rejected": {}, "views": {}}
