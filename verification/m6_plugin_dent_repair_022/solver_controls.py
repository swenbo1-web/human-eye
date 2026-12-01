"""Exercise the shipped shoulder estimator on controlled geometry without private assets."""
from __future__ import annotations

import argparse
from hashlib import file_digest
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path

import numpy as np


HERE = Path(__file__).resolve().parent
SOURCE = HERE.parents[1] / "human_eye_plugin/local_refine_dent.py"
RADIUS = 0.007
HEIGHT = 0.24


def estimator():
    loader = spec_from_file_location("checked_product_dent_estimator", SOURCE)
    module = module_from_spec(loader)
    loader.loader.exec_module(module)
    return module


def setup(offset, *, normal=False, blocked=False, folded=False, scale=1.0):
    sample = np.linspace(-1.25, 1.25, 21)
    x, y = (a.ravel() for a in np.meshgrid(sample, sample))
    resting = 0.13 * x - 0.07 * y + 0.08 * x * x - 0.04 * x * y - 0.03 * y * y
    bowl = np.maximum(0, 1 - ((x - offset[0]) / 0.6) ** 2 - ((y - offset[1]) / 0.48) ** 2) ** 3
    current = resting if normal else resting - HEIGHT * bowl
    points = RADIUS / scale * np.column_stack((x, y, current))
    anchor = points[10 * 21 + 10].copy()
    triangles = []
    for row in range(20):
        for column in range(20):
            i = row * 21 + column
            triangles.extend(((i, i+1, i+22), (i, i+22, i+21)))
    faces = np.asarray(triangles)
    if folded:
        faces[419] = faces[419, ::-1]
    edges = np.unique(np.sort(faces[:, [[0, 1], [1, 2], [2, 0]]].reshape(-1, 2), axis=1), axis=0)
    lengths = np.linalg.norm(points[edges[:, 0]] - points[edges[:, 1]], axis=1) * scale
    eligible = np.abs(x) <= 1.125
    if blocked:
        eligible &= x >= 0
    geodesic_taper = np.minimum(1.0, np.hypot(x, y))
    weight = (1-geodesic_taper)**4 * (4*geodesic_taper + 1) * eligible
    return points, anchor, eligible, weight, edges, lengths, faces


def check(module, label, offset, expected, *, fraction=0.08, **options):
    points, anchor, eligible, weight, edges, lengths, faces = setup(offset, **options)
    scale = options.get("scale", 1.0)
    outward = np.array([0., 0., 1.])
    delta, fit = module.solve_dent(points, anchor, outward, eligible, weight, edges, lengths, RADIUS, scale, fraction,
                                   faces=faces)
    assert fit["status"] == expected, (label, fit)
    assert np.array_equal(outward, [0., 0., 1.])
    assert not np.any(delta[~eligible]) and not np.any(delta[:, :2])
    assert np.all(delta[:, 2] >= 0) and np.all(delta[:, 2] * scale <= RADIUS * fraction + 1e-15)
    actual_gradient = np.max(np.linalg.norm(delta[edges[:, 0]] - delta[edges[:, 1]], axis=1)
                             * scale / lengths)
    assert actual_gradient <= 0.55
    if expected != "proposed":
        assert not np.any(delta)
    return delta, {"case": label, **fit, "actual_max_edge_gradient": float(actual_gradient)}


def main():
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--out", type=Path, required=True)
    output = args.parse_args().out
    module = estimator()
    plus, a = check(module, "shifted_dent_right", (0.17, -0.12), "proposed")
    minus, b = check(module, "shifted_dent_left", (-0.17, 0.12), "proposed")
    shallow, c = check(module, "same_dent_subtle", (0.17, -0.12), "proposed", fraction=0.036)
    scaled, d = check(module, "same_dent_in_centimetres", (0.17, -0.12), "proposed", scale=0.01)
    _, e = check(module, "normal_quadratic_surface", (0, 0), "unchanged", normal=True)
    _, f = check(module, "unsupported_one_sided_registration", (0, 0), "insufficient_evidence", blocked=True)
    _, g = check(module, "folded_support", (0, 0), "insufficient_evidence", folded=True)
    assert a["displacement_centre_world"][0] > 0 > b["displacement_centre_world"][0]
    assert a["displacement_centre_world"][1] < 0 < b["displacement_centre_world"][1]
    assert not np.array_equal(plus, minus)
    assert np.all(shallow <= plus) and np.any(shallow < plus)
    assert np.allclose(plus, scaled * 0.01, rtol=1e-12, atol=1e-14)
    with SOURCE.open("rb") as stream:
        identity = file_digest(stream, "sha256").hexdigest()
    footage = {"stage":"actual_product_cpu_synthetic_controls", "method":module.METHOD, "source_sha256":identity,
               "count":7, "private_asset_reads":0, "result":"pass", "tests":[a,b,c,d,e,f,g]}
    with output.open("x", encoding="utf8", newline="\n") as out:
        json.dump(footage, out, indent=2, ensure_ascii=False, allow_nan=False)
        out.write("\n")
    print(json.dumps({"result":footage["result"], "controls":footage["count"], "sha256":identity}))


if __name__ == "__main__":
    main()
