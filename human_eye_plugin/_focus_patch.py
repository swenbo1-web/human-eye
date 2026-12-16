"""Optional ranking of a compact relief on the current image grid.

Use only the existing first hits. Fit a smooth local background and a compact
radial component jointly. This is a cue to remeasure, never an estimate of a
prior surface. Final selection still requires the regular optical checks.
"""
import math

import numpy as np


def _neighborhood(samples, x, y):
    """Get local support in all four image quadrants, on one material."""
    center = samples[x, y]
    slot = center["slot"]
    values = []
    sectors = [0]*4
    for j in range(-4, 5):
        for i in range(-4, 5):
            if i*i+j*j > 16:
                continue
            point = samples.get((x+i, y+j))
            if not point or point["slot"] != slot:
                continue
            dz = float(center["depth"]-point["depth"])
            if i or j:
                distance = math.dist(center["uv"], point["uv"])
                if abs(dz) > 3*distance:
                    continue
            if i*j:
                sectors[2*int(j>0)+int(i>0)] += 1
            values.append((i, j, dz))
    if min(sectors) < 3 or len(values) < 32:
        return None
    return np.asarray(values, dtype=float).T


def _fit(basis, height, weights):
    weighted = weights[:, None]*basis
    coefficients, _, rank, _ = np.linalg.lstsq(weighted, weights*height, rcond=1e-10)
    if rank != basis.shape[1]:
        raise np.linalg.LinAlgError("singular neighborhood")
    return coefficients, height-basis@coefficients


def _compact_score(neighborhood):
    """Compare nested fits on the same robust weights in normalized grid units."""
    x, y, z = neighborhood
    r2 = x*x+y*y
    background = np.column_stack((np.ones(len(x)), x, y, x*x, x*y, y*y))
    # The support radius and width are tied to the two existing chord spans.
    model = np.column_stack((background, np.exp(-r2/(2*1.5**2))))
    weights = np.ones(len(x))
    for _ in range(2):
        _, residual = _fit(model, z, weights)
        spread = max(8e-6, 1.4826*float(np.median(np.abs(residual))))
        weights = np.sqrt(np.minimum(1., 2*spread/np.maximum(1e-12, np.abs(residual))))
    fit, residual = _fit(model, z, weights)
    _, smooth_error = _fit(background, z, weights)
    total = np.linalg.norm(smooth_error*weights)
    amplitude = float(fit[-1])
    if total <= 1e-12 or abs(amplitude) <= 16e-6:
        return None
    reduction = float(1.-(np.linalg.norm(residual*weights)/total)**2)
    # Scale the gain by the effective number of observations. The fixed
    # four-to-one contrast is a ranking guard, not a probability estimate:
    # adjacent rays on a triangle are correlated.
    precision = weights**2
    count = float(precision.sum()**2 / (precision@precision))
    if (count-model.shape[1])*reduction < 16.*(1.-reduction):
        return None
    # Reject ridges with no two-dimensional closure and unstable extrapolation
    # across an edge. Use observed departure above the fitted quadratic.
    offset = z-background@fit[:-1]
    actual = {(int(i), int(j)): float(v/amplitude) for i, j, v in zip(x, y, offset)}
    center = actual[0, 0]
    if not .55 <= center <= 1.45:
        return None
    pairs = 0
    for dx, dy in ((2,0), (0,2), (2,2), (2,-2)):
        if (dx,dy) in actual and (-dx,-dy) in actual:
            pairs += max(actual[dx,dy], actual[-dx,-dy]) <= center-.18
    if pairs < 3:
        return None
    return amplitude, reduction


def rank_compact(samples, rows, side, counts):
    """Sort eligible sections and keep their exact sample and chord evidence."""
    cache = {}
    ranked = []
    for (_, offset, y, x, axis), probes, departures in rows:
        if min(x, y, side-1-x, side-1-y) < 2:
            continue
        if (x,y) not in cache:
            data = _neighborhood(samples, x, y)
            try:
                cache[x,y] = None if data is None else _compact_score(data)
            except np.linalg.LinAlgError:
                cache[x,y] = None
        evidence = cache[x,y]
        if evidence is None:
            continue
        amplitude, reduction = evidence
        if departures[0]*amplitude <= 0 or departures[1]*amplitude <= 0:
            continue
        # Prefer coherent shape over raw height on a steep scan. The
        # bounded size term has diminishing returns above one sample pitch.
        pitch = math.dist(probes[1]["uv"], probes[2]["uv"])
        size = min(abs(amplitude)/pitch, 1.)
        score = reduction*math.sqrt(size)
        # Compare the two sections at this centre by their two-scale chord.
        tie = -min(map(abs, departures))
        ranked.append(((-score, tie, offset, y, x, axis), probes, departures))
    counts.update(interior_centers=len(cache),
                  supported_centers=sum(v is not None for v in cache.values()))
    return sorted(ranked, key=lambda row: row[0])
