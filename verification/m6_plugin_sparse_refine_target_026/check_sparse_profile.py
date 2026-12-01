"""Deterministic numeric checks for the sparse proposal. No scene or reference."""

from pathlib import Path
import sys
from types import ModuleType

import numpy as np


package = ModuleType("human_eye_plugin")
package.__path__ = [str(Path(__file__).resolve().parents[2] / "human_eye_plugin")]
sys.modules[package.__name__] = package

from human_eye_plugin.local_refine_sparse_profile import propose, target_residuals


def main():
    side, spacing = 9, .001
    grid = [(x, y) for y in range(side) for x in range(side)]
    vertices = np.array([(x * spacing, y * spacing, 0) for x, y in grid])
    triangles = []
    for y in range(side - 1):
        for x in range(side - 1):
            first = y * side + x
            triangles.extend(((first, first + 1, first + side),
                              (first + 1, first + side + 1, first + side)))
    faces = np.asarray(triangles)
    edges = np.unique(np.sort(faces[:, [[0, 1], [1, 2], [2, 0]]].reshape(-1, 2), axis=1), axis=0)
    i, j = edges.T
    lengths = np.linalg.norm(vertices[i] - vertices[j], axis=1)
    outward = np.array([0., 0., 1.])
    centre = np.array([4, 4, 0]) * spacing
    distance = np.linalg.norm(vertices - centre, axis=1) / (.004 * 1.2)
    weights = np.maximum(1 - distance, 0) ** 4 * (4 * distance + 1)
    weights[[k for k, (x, y) in enumerate(grid) if x in {0, side-1} or y in {0, side-1}]] = 0
    markers = [
        {"triangle": t, "vertices": faces[t].tolist(), "barycentric": [0.2, 0.3, 0.5],
         "target_mm": target, "interval_mm": [target - .05, target + .05]}
        for t, target in [(70, 2.25), (74, .3), (87, .6)]
    ]
    evidence = {"status": "qualified", "points": markers}
    inputs = (vertices, outward, weights, edges, lengths, 1.)
    delta, report = propose(evidence, *inputs, .00102, .55, 2e-6)
    assert report["status"] == "proposed"
    assert (delta[:, :2] == 0).all()
    assert (delta[weights == 0] == 0).all()
    assert delta[:, 2].min() == 0
    assert delta[:, 2].max() < .00102
    assert (np.linalg.norm(delta[i] - delta[j], axis=1) / lengths).max() <= .55
    assert delta[:, 2].sum() <= .00102 * weights.sum()
    residuals = target_residuals(markers, vertices, vertices + delta, outward, 1.)
    assert all(row["remaining_target_interval_mm"][0] >= 0 for row in residuals)
    assert any(row["remaining_target_interval_mm"][0] > 1 for row in residuals)
    assert all(row["lateral_change_mm"] == 0. for row in residuals)
    assert sum(delta[:, 2] > 0) > len({v for marker in markers for v in marker["vertices"]})

    relaxed, report = propose(evidence, *inputs, .000306, .55, 2e-6)
    assert report["status"] == "proposed"
    assert relaxed[:, 2].max() < .000306 and relaxed[:, 2].sum() < delta[:, 2].sum()
    reversed_delta, _ = propose({**evidence, "points": markers[::-1]}, *inputs, .00102, .55, 2e-6)
    assert np.allclose(delta, reversed_delta, atol=1e-15, rtol=0)

    absent, report = propose({"status": "insufficient_evidence", "reason": "control"}, *inputs, .00102, .55, 2e-6)
    assert absent is None and report["status"] == "insufficient_evidence" and report["reason"] == "control"
    protected_marker = {**markers[0], "vertices": faces[0].tolist()}
    absent, report = propose({**evidence, "points": [protected_marker]}, *inputs, .00102, .55, 2e-6)
    assert absent is None and report["reason"] == "sparse_target_outside_writable_brush"
    zero = {**markers[0], "target_mm": 0., "interval_mm": [-.05, .05]}
    absent, report = propose({**evidence, "points": [zero]}, *inputs, .00102, .55, 2e-6)
    assert absent is None and report["reason"] == "no_resolvable_outward_target"
    print("pass: slope, support, direction, single-stroke cap and dose, marked residuals, order and no-write decisions")


if __name__ == "__main__":
    main()
