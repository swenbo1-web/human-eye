"""Match a whole-view reference silhouette to the current orthographic source mesh."""
from __future__ import annotations

import numpy as np


def native_rows(pixels, faces, height):
    """Find both outer edges from triangle/row intersections at pixel centres."""
    left, right = np.full(height, np.inf), np.full(height, -np.inf)
    valid = (pixels[faces, 1].max(axis=1) >= .5) & (pixels[faces, 1].min(axis=1) < height)
    for triangle in pixels[faces[valid], :2]:
        low = max(0, int(np.ceil(triangle[:, 1].min() - .5)))
        high = min(height - 1, int(np.floor(triangle[:, 1].max() - .5)))
        if low > high:
            continue
        for a, b in zip(triangle, triangle[[1, 2, 0]], strict=True):
            if a[1] == b[1]:
                continue
            y0, y1 = sorted((a[1], b[1]))
            begin = max(low, int(np.ceil(y0 - .5)))
            end = min(high + 1, int(np.ceil(y1 - .5)))
            if begin < end:
                samples = a[0] + (np.arange(begin, end) + .5 - a[1]) * (b[0] - a[0]) / (b[1] - a[1])
                np.minimum(left[begin:end], samples, out=left[begin:end])
                np.maximum(right[begin:end], samples, out=right[begin:end])
    return np.column_stack((left, right))


def reference_rows(mask):
    existing = mask.any(axis=1)
    left, right = np.full(len(mask), np.inf), np.full(len(mask), -np.inf)
    left[existing] = np.argmax(mask[existing], axis=1)
    right[existing] = mask.shape[1] - np.argmax(mask[existing, ::-1], axis=1)
    return np.column_stack((left, right))


def box_iou(a, b):
    intersection = np.maximum(np.minimum(a[2:], b[2:]) - np.maximum(a[:2], b[:2]), 0)
    shared = np.prod(intersection)
    return float(shared / (np.prod(a[2:] - a[:2]) + np.prod(b[2:] - b[:2]) - shared))


def silhouette_box(mask):
    y, x = np.nonzero(mask)
    if not len(x):
        raise ValueError("reference_has_no_visible_foreground")
    return np.array([x.min(), y.min(), x.max() + 1, y.max() + 1], dtype=np.float64)


def shoulder_rows(box):
    """Public view-relative range covering both upper-torso sides."""
    height = box[3] - box[1]
    return int(box[1] + .15 * height), int(box[1] + .42 * height)


def deviations(reference, current, box):
    finite = np.isfinite(reference) & np.isfinite(current)
    residual = np.zeros_like(reference)
    np.subtract(reference, current, out=residual, where=finite)
    candidates = []
    shoulder_begin, shoulder_end = shoulder_rows(box)
    for index in (0, 1):
        for sign in (-1, 1):
            values = sign * residual[:, index]
            significant = np.flatnonzero(values >= 3.)
            groups = np.split(significant, np.flatnonzero(np.diff(significant) > 4) + 1)
            for rows in groups:
                if len(rows) < 4:
                    continue
                peak = float(values[rows].max())
                kind = "sustained" if len(rows) >= 14 else "local_peak"
                if kind == "local_peak" and peak < 5:
                    continue
                intersects = (rows >= shoulder_begin) & (rows < shoulder_end)
                if np.count_nonzero(intersects) < len(rows) * .75:
                    continue
                start, end = int(rows[0]), int(rows[-1]) + 1
                area = float(values[rows].sum())
                cols = np.concatenate((reference[rows, index], current[rows, index]))
                window = (max(0, int(np.floor(cols.min())) - 8), start - 8,
                          int(np.ceil(cols.max())) + 8, end + 8)
                box_area = (window[2] - window[0]) * (window[3] - window[1])
                if box_area > .2 * (box[2] - box[0]) * (box[3] - box[1]):
                    continue
                candidates.append({"edge": index, "correction_sign": sign, "begin": start, "end": end,
                                   "kind": kind, "area_px2": area, "peak_px": peak,
                                   "window": list(window)})
    return sorted(candidates, key=lambda c: (-c["area_px2"], -c["peak_px"], c["begin"], c["edge"])), residual


def deformation(pixels, current, residual, region, point_pixels, max_delta_px):
    """Transfer the observed per-row contour correction with bounded local falloff."""
    edge, begin, end = (region[k] for k in ("edge", "begin", "end"))
    rows = np.arange(len(current)) + .5
    mask = np.isfinite(current[:, edge])
    y = pixels[:, 1]
    edge_x = np.interp(y, rows[mask], current[mask, edge])
    xdistance = np.abs(pixels[:, 0] - edge_x)
    # Also keep only the front-depth band around the verified surface ray hits.
    order = np.argsort(point_pixels[:, 1])
    depth = np.interp(y, point_pixels[order, 1], point_pixels[order, 2])
    depth_distance = np.abs(pixels[:, 2] - depth)
    xspan = min(90., max(28., 4.5 * region["peak_px"]))
    zspan = min(78., max(24., 4. * region["peak_px"]))
    fx = np.clip(1 - xdistance / xspan, 0, 1)
    fz = np.clip(1 - depth_distance / zspan, 0, 1)
    weights = (fx * fx * (3. - 2. * fx)) * (fz * fz * (3. - 2. * fz))
    profile = np.zeros(len(rows))
    profile[begin:end] = np.maximum(residual[begin:end, edge] * region["correction_sign"], 0)
    profile = np.convolve(profile, np.array([1., 2., 3., 2., 1.]) / 9., mode="same")
    value = np.interp(y, rows, profile, left=0., right=0.) * weights * region["correction_sign"]
    return np.clip(value, -max_delta_px, max_delta_px)
