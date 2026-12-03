"""Independent optics checks for native same-direction local context."""
from __future__ import annotations

from hashlib import sha256
from io import BytesIO
from pathlib import Path

import numpy as np
from PIL import Image

F32 = float(np.finfo(np.float32).eps)


def need(ok, reason):
    if not ok:
        raise ValueError(reason)


def matrices(camera):
    view, projection = (np.array(camera[name], dtype=np.float64)
                        for name in ("view_matrix", "projection_matrix"))
    need(camera["projection"] == "orthographic"
         and all(m.shape == (4, 4) and np.isfinite(m).all() for m in (view, projection))
         and np.array_equal(view[3], [0, 0, 0, 1]) and np.array_equal(projection[3], [0, 0, 0, 1])
         and np.max(abs(view[:3, :3] @ view[:3, :3].T - np.eye(3))) <= 32 * F32,
         "camera matrices do not describe the actual orthographic render")
    return view, projection


def parent_address(window, child_size, row, column):
    return (window["top"] + (row + .5) * window["height"] / child_size[1] - .5,
            window["left"] + (column + .5) * window["width"] / child_size[0] - .5)


def continuous_segment(camera, row, column):
    view, projection = matrices(camera)
    width, height = camera["size_px"]
    need(-.5 <= row <= height - .5 and -.5 <= column <= width - .5, "continuous pixel leaves original view")
    nx, ny = 2 * (column + .5) / width - 1, 1 - 2 * (row + .5) / height
    inverse = np.linalg.inv(projection @ view)
    clips = [inverse @ [nx, ny, nz, 1] for nz in (-1, 1)]
    need(all(np.isfinite(v).all() and abs(v[3]) > 1e-12 for v in clips), "invalid world-space clipping segment")
    return view, *(v[:3] / v[3] for v in clips)


def projection_equivalence(parent, child, window):
    pv, pp = matrices(parent)
    cv, cp = matrices(child)
    width, height = parent["size_px"]
    left, top, w, h = (window[k] for k in ("left", "top", "width", "height"))
    need(all(type(v) is int for v in (left, top, w, h)) and w > 0 and h > 0
         and 0 <= left <= width - w and 0 <= top <= height - h, "viewport lies outside parent")
    need(all(parent[key] == child[key] for key in ("clip_start_m", "clip_end_m"))
         and np.array_equal(pv[:3, :3], cv[:3, :3]) and np.array_equal(pv[2], cv[2]),
         "child moved optical direction or near/far planes")
    t = np.array([[width / w, 0, 0, (width - 2 * left) / w - 1],
                  [0, height / h, 0, 1 - (height - 2 * top) / h],
                  [0, 0, 1, 0], [0, 0, 0, 1]], dtype=np.float64)
    expected = t @ pp @ pv
    actual = cp @ cv
    error = float(np.max(abs(actual - expected)))
    # Blender produces float32 projection and view matrices. The reference
    # multiplication and viewport transform are evaluated independently in f64.
    limit = 24 * F32 * max(1., float(np.max(abs(expected))))
    need(error <= limit, "child projection does not match the declared continuous window")
    return {"clip_matrix_max_abs": error, "clip_matrix_limit": limit}


def front_key(oracle):
    return (oracle["status"], sorted((p["host_id"], p["instance_id"], p["source_triangle_index"])
                                    for p in oracle["front_candidates"]))


def paired_ray(parent, child, window, row, col, cast):
    rc = parent_address(window, child["camera"]["size_px"], row, col)
    parent_ray = continuous_segment(parent["camera"], *rc)
    child_ray = continuous_segment(child["camera"], row, col)
    _, pn, pf = parent_ray
    _, cn, cf = child_ray
    # Endpoints use the serialized inverse projection. Scale the far endpoint
    # by its own magnitude, never relax surface comparisons using the far plane.
    near_bound = 32 * F32 * max(1., float(np.max(np.abs(pn))))
    far_bound = 32 * F32 * max(1., float(np.max(np.abs(pf))))
    near_error = float(np.max(abs(pn-cn)))
    far_error = float(np.max(abs(pf-cf)))
    need(near_error <= near_bound and far_error <= far_bound, "rays disagree at real clipping planes")
    first = cast(*parent["geometry"], *parent_ray, True)
    second = cast(*child["geometry"], *child_ray, True)
    need(front_key(first) == front_key(second), "continuous parent and actual child disagree on the current foremost surface")
    if second["status"] == "unique":
        f, = first["front_candidates"]
        s, = second["front_candidates"]
        need(np.max(abs(np.asarray(f["world_m"])-s["world_m"])) <= near_bound,
             "continuous parent and child cross different world points")
    nearest = [round(v) for v in rc]
    rounded_ray = continuous_segment(parent["camera"], *nearest)
    rounded = cast(*parent["geometry"], *rounded_ray, True)
    return {"child_rc": [row, col], "continuous_parent_rc": list(rc), "nearest_parent_rc": nearest,
            "continuous_parent": first, "actual_child": second, "nearest_parent": rounded,
            "rounded_changes_unique_source": (first["status"] == rounded["status"] == "unique"
                                               and front_key(first) != front_key(rounded)),
            "near_error_m": near_error, "far_error_m": far_error,
            "near_limit_m": near_bound, "far_limit_m": far_bound}


def image(raw):
    with Image.open(BytesIO(raw)) as source:
        need(source.format == "PNG", "independent RGB scorer requires actual PNG files")
        source.load()
        return source.convert("RGB")


def rgb_metrics(parent, child, window, reference=None):
    orig, zoom = image(parent), image(child)
    x, y = window["left"], window["top"]
    crop = orig.crop((x, y, x + window["width"], y + window["height"]))
    zoom_values = np.asarray(zoom).astype(np.int16)
    reference_values = None if reference is None else np.asarray(image(reference)).astype(np.int16)
    need(reference_values is None or zoom_values.shape == reference_values.shape,
         "independent reference dimensions differ from actual child")
    keys = {"nearest": Image.Resampling.NEAREST, "bilinear": Image.Resampling.BILINEAR,
            "bicubic": Image.Resampling.BICUBIC}

    def compare(left, right):
        delta = np.max(np.abs(left - right), axis=2)
        return {"equal_rgb_pixels": int(np.count_nonzero(delta == 0)),
                "different_rgb_pixels": int(np.count_nonzero(delta)),
                "mean_max_channel_abs_0_255": float(delta.mean()),
                "maximum_channel_abs_0_255": int(delta.max())}

    against_zoom, against_reference = {}, {}
    for key, method in keys.items():
        interpolation = np.asarray(crop.resize(zoom.size, method)).astype(np.int16)
        against_zoom[key] = compare(zoom_values, interpolation)
        if reference_values is not None:
            against_reference[key] = compare(reference_values, interpolation)
    info = {"verified_reference": reference is not None, "pixels": zoom.width * zoom.height,
            "child_vs_parent_interpolations": against_zoom,
            "parent_sha256": sha256(parent).hexdigest(), "child_sha256": sha256(child).hexdigest()}
    if reference_values is not None:
        metric = "mean_max_channel_abs_0_255"
        actual = compare(zoom_values, reference_values)
        threshold = .5 * min(row[metric] for row in against_reference.values())
        info.update(child_vs_reference=actual, reference_vs_parent_interpolations=against_reference,
                    pass_threshold=threshold, passed=actual[metric] <= threshold,
                    reference_sha256=sha256(reference).hexdigest())
    return info
