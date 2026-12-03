"""Check the one fixed edge-based distribution without a Blender write."""
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from human_eye_plugin.local_refine_transition_guide import distribute, validate_guide


def regular_grid(n):
    vertices = np.indices((n, n)).reshape(2, -1).T
    grid = np.arange(n * n).reshape(n, n)
    i = np.concatenate([grid[:-1].ravel(), grid[:, :-1].ravel(), grid[:-1, :-1].ravel()])
    j = np.concatenate([grid[1:].ravel(), grid[:, 1:].ravel(), grid[1:, 1:].ravel()])
    edges = np.column_stack([i, j])
    lengths = np.linalg.norm(vertices[i] - vertices[j], axis=1) * 0.001
    return grid, edges, lengths


def main():
    grid, edges, lengths = regular_grid(9)
    rings = np.minimum.reduce(np.indices(grid.shape).tolist() + [8 - a for a in np.indices(grid.shape)])
    a = np.minimum(rings, 3).ravel() * 0.0002
    line = grid[6, 2:7]
    marks = grid[3, [3, 4, 5]]
    out, reason = distribute(a, line, marks, edges, lengths, .55, 2e-6, lambda: None)
    assert reason is None and out is not None
    assert np.all(out[line] == 0) and np.array_equal(out[marks], a[marks])
    assert np.all(out[a == 0] == 0) and out.min() >= 0
    assert 0 <= a.sum() - out.sum() <= 6e-6 and out.max() <= a.max()
    assert not np.array_equal(out, a)
    assert np.max(np.abs(out[edges[:, 0]] - out[edges[:, 1]]) / lengths) <= .55 + 1e-10
    sharp = a.copy()
    sharp[marks[0]] = .002
    refused, why = distribute(sharp, grid[4, 2:7], marks, edges, lengths, .55, 2e-6, lambda: None)
    assert refused is None and why == "transition_guide_and_markers_incompatible"
    for g in ({"vertices": [3, 9], "faces": [41]}, {"vertices": [], "faces": []}):
        validate_guide(g)
    for g in ({"vertices": [3, 3], "faces": [41]}, {"vertices": [3], "faces": []},
              {"vertices": [3, 9], "faces": [True]}, {"vertices": [3, 9], "faces": [41], "targets": []}):
        try:
            validate_guide(g)
        except ValueError:
            continue
        raise AssertionError("Invalid registration entered the along-surface solver")
    print({"status": "pass", "initial_dose_mm": float(a.sum() * 1000), "guided_dose_mm": float(out.sum() * 1000),
           "peak_mm": float(out.max() * 1000), "fixed_line_vertices": len(line),
           "exact_marker_vertices": len(marks), "incompatible_rejected": why})


if __name__ == "__main__":
    main()
