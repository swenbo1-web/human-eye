"""Condition a small frozen eye-surface model on observed skin samples."""

import numpy as np


GRID = (13, 25)
SCHEMA = "eye-depth-pca-066-v1"
NOISE = 0.004
MAX_MODE = 3
MAX_COEFFICIENT = 2.5


def grid():
    x, y = np.meshgrid(np.linspace(-1., 1., GRID[1]), np.linspace(-1., 1., GRID[0]))
    return np.column_stack((x.ravel(), y.ravel()))


def _affine(xy):
    return np.column_stack((np.ones(len(xy)), xy))


def _interpolate(fields, xy):
    x, y = ((xy + 1.) * ((GRID[1]-1)/2, (GRID[0]-1)/2)).T
    ix, iy = np.floor(x).astype(int), np.floor(y).astype(int)
    ux, uy = np.minimum(ix+1, GRID[1]-1), np.minimum(iy+1, GRID[0]-1)
    dx, dy = x-ix, y-iy
    return (fields[:,iy,ix]*(1-dx)*(1-dy) + fields[:,iy,ux]*dx*(1-dy)
            + fields[:,uy,ix]*(1-dx)*dy + fields[:,uy,ux]*dx*dy).T


def learned_depth(model, observed_xy, observed_z_norm, target_xy, weights=None):
    """Predict normalized depth within the registered eye-patch grid."""
    if not isinstance(model, dict) or model.get("schema") != SCHEMA or model.get("shape") != list(GRID):
        raise ValueError("Unrecognized eye-surface model")
    mean = np.asarray(model["mean"], dtype=np.float64)
    modes = np.asarray(model["modes"], dtype=np.float64)
    size = int(np.prod(GRID))
    if mean.shape != (size,) or modes.ndim != 2 or not 1 <= len(modes) <= MAX_MODE or modes.shape[1] != size:
        raise ValueError("Eye-surface model dimensions are invalid")
    fields = np.vstack((mean,modes)).reshape(-1,*GRID)
    if not np.all(np.isfinite(fields)) or np.max(np.abs(fields)) > .5:
        raise ValueError("Eye-surface fields are out of bounds")
    xy, z, target = map(lambda values: np.asarray(values,dtype=np.float64),
                        (observed_xy, observed_z_norm, target_xy))
    for array in (xy,target):
        if array.ndim != 2 or array.shape[1] != 2 or not np.all(np.isfinite(array)) or np.max(np.abs(array),initial=0) > 1.:
            raise ValueError("Point lies outside the registered eye-patch grid")
    weight = np.ones(len(xy)) if weights is None else np.asarray(weights,dtype=np.float64)
    if z.shape != (len(xy),) or weight.shape != z.shape or len(xy) < 12 or not np.all(np.isfinite(z)):
        raise ValueError("Insufficient registered depth samples")
    if not np.all(np.isfinite(weight)) or np.any(weight <= 0.) or np.any(weight > 1.):
        raise ValueError("Invalid depth confidence")
    sw = np.sqrt(weight)
    observed_affine = _affine(xy)
    if np.linalg.matrix_rank(sw[:,None]*observed_affine) < 3:
        raise ValueError("Registered depth samples are spatially degenerate")
    observed_fields = _interpolate(fields, xy)
    joint = np.column_stack((observed_affine, observed_fields[:,1:]))
    penalty = np.column_stack((np.zeros((len(modes),3)), np.eye(len(modes)))) * NOISE*np.sqrt(weight.sum())
    parameters = np.linalg.lstsq(np.vstack((sw[:,None]*joint, penalty)),
                                 np.r_[sw*(z-observed_fields[:,0]),np.zeros(len(modes))],rcond=None)[0]
    coeff = np.clip(parameters[3:], -MAX_COEFFICIENT, MAX_COEFFICIENT)
    affine = np.linalg.lstsq(sw[:,None]*observed_affine, sw*(z-observed_fields[:,0]-observed_fields[:,1:]@coeff),
                            rcond=None)[0]
    target_fields = _interpolate(fields,target)
    return _affine(target) @ affine + target_fields[:,0] + target_fields[:,1:] @ coeff
