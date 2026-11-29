"""The 014 local pixel comparison without any edit or repair solver."""
from __future__ import annotations

import math

import numpy as np

SIDES = ("image_left", "image_right")
PAD = 8  # Same pixel margin as the existing 011 observation window.


def alpha(path, size):
    from PIL import Image

    with Image.open(path) as image:
        if image.size != size or image.mode != "RGBA":
            raise ValueError("registered_recheck_frames_must_match_rgba_camera")
        return np.asarray(image.getchannel("A")) >= 128


def clip_window(bounds, size):
    x0, y0, x1, y1 = bounds
    clipped = [max(0, x0), max(0, y0), min(size[0], x1), min(size[1], y1)]
    if not clipped[0] < clipped[2] or not clipped[1] < clipped[3]:
        raise ValueError("local_recheck_window_outside_registered_canvas")
    return clipped


def normal_window(side, facts, reference, size):
    cols, rows = [], []
    for item in facts["rows"]:
        y = item["row"]
        edge = alpha_edge(reference, side, y, 0, size[0])
        if edge is not None:
            rows.append(y)
            cols.extend((edge, item["outline_x"], item["witness"]["pixel"][0]))
    if not rows:
        return None
    return clip_window([math.floor(min(cols)) - PAD, min(rows) - PAD,
                        math.ceil(max(cols)) + PAD, max(rows) + 1 + PAD], size)


def alpha_edge(mask, side, y, x0, x1):
    """Outer foreground transition, missing when the boundary is clipped."""
    cols = np.flatnonzero(mask[y, x0:x1])
    if not cols.size:
        return None
    if side == SIDES[0]:
        return x0 + int(cols[0]) if cols[0] > 0 else None
    return x0 + int(cols[-1]) + 1 if cols[-1] < x1 - x0 - 1 else None


def region(side, window, requested, visible, frames):
    x0, y0, x1, y1 = window
    native = {row["row"]: row for row in visible}
    at_boundary = []
    undecided = []
    values = []
    live = next(reversed(frames))
    for y in requested:
        if y not in native or not y0 <= y < y1:
            undecided.append(y)
            continue
        witness = native[y]
        edges = {key: alpha_edge(mask, side, y, x0, x1) for key, mask in frames.items()}
        if any(x is None for x in edges.values()):
            at_boundary.append(y)
            continue
        # The rendered edge must agree with the source-owned projected edge up to
        # two pixels of rasterization. Do not ascribe clutter alpha to the sleeve.
        if abs(witness["outline_x"] - edges[live]) > 2:
            undecided.append(y)
            continue
        values.append({**witness, "x_px": edges, "delta_px": {
            key: x - edges["reference"] for key, x in edges.items() if key != "reference"
        }})
    diff = [abs(row["delta_px"][live]) for row in values]
    summary = {"side": side, "window": window, "unit": "px", "requested_rows": len(requested),
               "source_owned_rows": len(native), "comparable_rows": len(values),
               "unknown_rows": len(undecided) + len(at_boundary),
               "matching_rows": sum(d == 0 for d in diff),
               "max_abs_difference_px": max(diff, default=None)}
    if "before" in frames:
        summary["before_max_abs_difference_px"] = max(
            (abs(row["delta_px"]["before"]) for row in values), default=None)
    if len(values) < math.ceil(.80 * len(requested)):
        summary["finding"] = "insufficient_local_visibility"
    elif not summary["unknown_rows"] and not any(diff):
        summary["finding"] = "matches_on_all_checked_rows"
    elif any(diff):
        summary["finding"] = "measured_residual"
    else:
        summary["finding"] = "matches_on_comparable_rows_only"
    return {"summary": summary, "requested_row_indices": requested,
            "unbound_or_unverified_rows": undecided, "clipped_or_missing_edge_rows": at_boundary,
            "rows": values}
