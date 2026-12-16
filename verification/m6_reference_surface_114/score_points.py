"""Retrospective utility only. Labels are never consumed by the current analyser."""
import math

import numpy as np


def categories(mask, signs, faces):
    valid = [i for i, value in enumerate(mask) if value]
    adjacent = [[i, i+1] for i in valid if i+1 in valid and signs[i] == signs[i+1] != 0]
    return dict(indices=valid, primary=bool(mask and mask[len(mask)//2]), any=bool(valid),
                adjacent=adjacent,
                distinct=[pair for pair in adjacent if faces[pair[0]] != faces[pair[1]]])


def evaluate(result, points, delta_mm, *, direction):
    """Positive means current is deeper. Input has one ground-truth offset per vertex."""
    delta = np.asarray(delta_mm, dtype=float)
    if not (delta.ndim == 1 and delta.size and np.isfinite(delta).all() and direction in (-1,0,1)):
        raise ValueError("invalid label")
    peak = float(np.abs(delta).max())
    if (peak == 0) != (direction == 0) or (direction*delta < -1e-7).any():
        raise ValueError("wrong change sign")
    if not (len(result["stations"]) == len(points) and len(points) in (0, 1, 5)):
        raise ValueError("inconsistent measurement count")
    hits, useful, alerts, values, faces, signs, truth = [], [], [], [], [], [], []
    for point, row in zip(points, result["stations"]):
        if (point["triangle"] != row["triangle"] or point["pixel"] != row["pixel"]
                or row["review_sign"] not in (-1, 0, 1)):
            raise ValueError("changed measurement")
        ids, weights = point["ordered_vertices"], point["barycentric"]
        if (len(ids) != 3 or any(type(x) is not int or x < 0 or x >= len(delta) for x in ids)
                or len(weights) != 3 or min(weights) < 0 or not math.isclose(sum(weights),1)):
            raise ValueError("invalid corner coordinates")
        d = math.fsum(float(delta[j])*w for j,w in zip(ids, weights))
        hit = direction != 0 and d*direction >= peak/2 and abs(d) > 0.008
        hits.append(hit)
        alerts.append(bool(row["review_sign"]))
        useful.append(hit and direction == row["review_sign"])
        signs.append(row["review_sign"])
        truth.append(int(np.sign(d)))
        values.append(d)
        faces.append(point["triangle"])
    return dict(peak_mm=peak, actual_mm=values, measured=len(points),
                raw=categories(hits, truth, faces), review=categories(alerts, signs, faces),
                confirmed=categories(useful, signs, faces))
