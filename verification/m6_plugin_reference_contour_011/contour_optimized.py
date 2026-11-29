"""Vectorize the original row intersections with bounded transient arrays."""
import numpy as np


def native_rows_vectorized(pixels, faces, height):
    left, right = np.full(height, np.inf), np.full(height, -np.inf)
    triangles = pixels[faces, :2]
    for first in range(0, len(triangles), 341):
        block = triangles[first:first + 341]
        origin = block.reshape(-1, 2)
        endpoint = block[:, [1, 2, 0]].reshape(-1, 2)
        lo = np.minimum(origin[:, 1], endpoint[:, 1])
        hi = np.maximum(origin[:, 1], endpoint[:, 1])
        start = np.ceil(np.clip(lo - .5, 0, height)).astype(np.int32)
        end = np.ceil(np.clip(hi - .5, 0, height)).astype(np.int32)
        counts = end - start
        total = int(counts.sum())
        if total == 0:
            continue
        offsets = np.r_[0, np.cumsum(counts[:-1], dtype=np.int64)]
        source = np.repeat(np.arange(len(origin), dtype=np.int32), counts)
        row = start[source] + np.arange(total) - offsets[source]
        a, b = origin[source], endpoint[source]
        x = a[:, 0] + (row + .5 - a[:, 1]) * (b[:, 0] - a[:, 0]) / (b[:, 1] - a[:, 1])
        np.minimum.at(left, row, x)
        np.maximum.at(right, row, x)
    return np.column_stack((left, right))
