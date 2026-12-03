"""Read-only feasibility check on the archived Fengchi V21 reference eye and saved draft."""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def errors(measured, predicted):
    difference = np.abs(np.asarray(measured) - np.asarray(predicted))
    return {
        "points": int(difference.size),
        "rms_mm": float(np.sqrt(np.mean(difference ** 2))),
        "p95_mm": float(np.percentile(difference, 95)),
        "maximum_mm": float(np.max(difference)),
    }


def project(point, camera):
    width, height = camera["full_resolution"]
    assert width == height
    transform = np.asarray(camera["world_camera"])
    offset = (point - transform[:3, 3]) @ transform[:3, :3]
    assert offset[2] < 0
    pixels = np.asarray([width / 2, height / 2])
    pixels += offset[:2] * np.asarray([1, -1]) * width / camera["scale"]
    left, top, right, bottom = camera["crop"] or [0, 0, width, height]
    assert left <= pixels[0] < right and top <= pixels[1] < bottom
    return pixels - np.asarray([left, top])


def anchor_projection(before, after, registration, cameras):
    for field in ("native_base", "triangles", "polygons", "material_slots", "triangle_loops", "matrix"):
        assert np.array_equal(before[field], after[field]), field
    triangle = before["triangles"][registration["source_triangle"]]
    assert np.array_equal(triangle, registration["source_vertices"])
    weights = np.asarray(registration["barycentric"])
    assert abs(weights.sum() - 1) < 1e-9
    start, end = [weights @ state["world"][triangle] for state in (before, after)]
    assert np.linalg.norm(start - registration["point_world"]) < 1e-6
    views = {}
    for label, camera in cameras.items():
        initial = project(start, camera)
        final = project(end, camera)
        views[label] = {
            "start_px": initial.tolist(), "end_px": final.tolist(),
            "separation_px": float(np.linalg.norm(final - initial)),
        }
    return {
        "source_triangle": int(registration["source_triangle"]),
        "mesh_points": int(len(before["world"])),
        "moved_from_source": int(np.count_nonzero(np.any(before["local"] != after["local"], axis=1))),
        "movement_mm": float(1000 * np.linalg.norm(end - start)),
        "views": views,
    }


def profile_holdout(x, y, depth, half_width):
    # No data inside the missing interval are used to compute either curve.
    a = half_width
    step = 0.5
    outside = [int(np.flatnonzero(x == v)[0]) for v in (-a - step, -a, a, a + step)]
    hidden = np.abs(x) < a
    t = (x[hidden] + a) / (2 * a)
    rows, actual, linear, curved = [], [], [], []
    for index, row in enumerate(depth):
        if not np.isfinite(row[outside]).all() or not np.isfinite(row[hidden]).all():
            continue
        outer_left, left, right, outer_right = row[outside]
        slope_left = (left - outer_left) / step
        slope_right = (outer_right - right) / step
        blend = ((2 * t**3 - 3 * t**2 + 1) * left + (-2 * t**3 + 3 * t**2) * right
                 + (t**3 - 2 * t**2 + t) * 2 * a * slope_left
                 + (t**3 - t**2) * 2 * a * slope_right)
        rows.append(float(y[index]))
        linear.extend((1 - t) * left + t * right)
        curved.extend(blend)
        actual.extend(row[hidden])
    return {"span_mm": 2 * a, "rows_of_13": rows,
            "chord": errors(actual, linear) if actual else None,
            "boundary_tangent_cubic": errors(actual, curved) if actual else None}


def area_holdout(x, y, depth, half_width):
    # Centered ellipse, 1.5 mm high. Both candidates see only the same 0.5 mm outer band.
    a, b = half_width, 0.75
    xx, yy = np.meshgrid(x, y)
    u, v = xx / a, yy / b
    hidden = u*u + v*v < 1
    ring = ~hidden & ((xx / (a + 0.5))**2 + (yy / (b + 0.5))**2 <= 1)
    support = ring & np.isfinite(depth)
    score = hidden & np.isfinite(depth)
    angle = np.arctan2(v[support], u[support])
    sectors = np.histogram(angle, np.linspace(-np.pi, np.pi, 9))[0]
    result = {
        "width_mm": 2 * a, "height_mm": 2 * b, "surrounding_points": int(support.sum()),
        "support_in_eight_sectors": sectors.tolist(), "total_interior": int(hidden.sum()),
        "measured_interior": int(score.sum()),
    }
    if np.any(sectors == 0) or not score.any():
        result["status"] = "insufficient_surrounding_or_scoring_data"
        return result
    columns = np.stack((np.ones_like(u), u, v, u*u, u*v, v*v), axis=-1)
    center_depth = depth[support].mean()
    for label, count in (("plane", 3), ("quadratic", 6)):
        coefficients, _, rank, _ = np.linalg.lstsq(
            columns[support, :count], depth[support] - center_depth, rcond=None)
        assert rank == count
        prediction = columns[score, :count] @ coefficients + center_depth
        result[label] = errors(depth[score], prediction)
    result["status"] = "scored"
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runs", type=Path)
    args = parser.parse_args()
    original = args.runs / "M6-PLUGIN-REFINE-OPPOSITE-EYE-048"
    draft = args.runs / "M6-PLUGIN-REFINE-BOUNDED-VISIBILITY-052"
    paths = {
        "original_geometry": original / "native/base/NATIVE.npz",
        "draft_geometry": draft / "ordinary/candidate_001/COLD_BALANCED/NATIVE.npz",
        "anchor": original / "INPUTS.json",
        "front_camera": original / "visual/front_registered_001/before/RENDERED.json",
        "draft_cameras": draft / "presentation/verified_001/balanced/RENDER.json",
        "original_cameras": draft / "presentation/verified_001/base/RENDER.json",
        "rays": original / "registration/BASE_POINTS.json",
        "grid": original / "registration/PATCH_GRID.npz",
    }
    front_render = read_json(paths["front_camera"])
    old_render = read_json(paths["original_cameras"])
    new_render = read_json(paths["draft_cameras"])
    assert front_render["owned_copy"]["sha256"] == old_render["source"]["sha256"]
    front = front_render["images"]["front_material"]
    cameras = {"both_eyes_frontal": {"world_camera": front["world_camera"], "scale": front["scale"],
                                     "full_resolution": front["resolution"], "crop": None}}
    for view in ("target_angle", "closeup"):
        camera = old_render["images"][view]["camera"]
        assert camera == new_render["images"][view]["camera"]
        cameras[view] = camera
    registration = read_json(paths["anchor"])["registration"]
    with np.load(paths["original_geometry"]) as before, np.load(paths["draft_geometry"]) as after:
        projection = anchor_projection(before, after, registration, cameras)
    with np.load(paths["grid"]) as grid:
        x, y = grid["offset_temple_mm"], grid["offset_up_mm"]
    points = read_json(paths["rays"])["reference"]
    depth = np.full((len(y), len(x)), np.nan)
    assert len(points) == len(y)
    for i, row in enumerate(points):
        assert len(row) == len(x)
        for j, point in enumerate(row):
            if point["status"] == "measured":
                depth[i, j] = 1000 * point["front"]["world"][0]
    result = {
        "source_sha256": {key: sha256(path) for key, path in paths.items()},
        "artifact_blend_sha256": {"original": old_render["source"]["sha256"],
                                  "draft": new_render["source"]["sha256"]},
        "projection": projection,
        "reference_eye_measured_grid": int(np.isfinite(depth).sum()),
        "reference_eye_total_grid": int(depth.size),
        "line_holdouts": [profile_holdout(x, y, depth, a) for a in (1.5, 2.5)],
        "area_holdouts": [area_holdout(x, y, depth, a) for a in (1.5, 2.5)],
    }
    print(json.dumps(result, ensure_ascii=True, allow_nan=False, indent=2))


if __name__ == "__main__":
    main()
