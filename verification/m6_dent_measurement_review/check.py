"""Offline controls for interpreting surface distance as a local repair measurement."""

import argparse
import hashlib
import json
import math
import sys
from fractions import Fraction
from pathlib import Path


def distance_controls(np, mesh_type, measure):
    # Coordinates are metres. The four corner vertices are shared across the rims.
    half_width = 1 / 256
    faces = np.array([(0, 1, 4), (1, 2, 4), (2, 3, 4), (3, 0, 4)], dtype=np.int64)

    def patch(name, rim_mm, centre_mm):
        points = np.array([
            (-half_width, -half_width, rim_mm / 1000),
            ( half_width, -half_width, rim_mm / 1000),
            ( half_width,  half_width, rim_mm / 1000),
            (-half_width,  half_width, rim_mm / 1000),
            (0, 0, centre_mm / 1000),
        ])
        return mesh_type(name, "#" + name, name, points, faces, None, (100, 140, 180),
                         False, local_axes=np.eye(3), pivot_world=np.zeros(3),
                         axes_source="host", axes_confidence="explicit",
                         axes_reason="analytic_patch")

    reference = patch("reference", 0, 0)
    rows = []
    for name, rim, centre, expected_min_mm in [
        ("recessed", 0, -0.5, 0), ("partly_filled", 0, -0.2, 0),
        ("level", 0, 0, 0), ("overfilled", 0, 0.2, 0),
        ("whole_patch_below", -0.5, -0.5, 0.5), ("whole_patch_above", 0.5, 0.5, 0.5),
    ]:
        current = patch(name, rim, centre)
        receipt = measure(current, reference, lambda stage: None)
        assert receipt["measurement_valid"] and receipt["witness_status"] == "measured"
        distance_mm = 1000 * receipt["distance_m"]
        assert math.isclose(distance_mm, expected_min_mm, abs_tol=1e-10)
        if distance_mm == 0:
            assert receipt["direction_status"] == "not_applicable"
            assert receipt["point_a_world"] == receipt["point_b_world"]
        else:
            assert receipt["direction_status"] == "measured"
        # Independent centre correspondence and constant outward axis supplied by this fixture.
        signed_gap_mm = 1000 * float(reference.vertices[4, 2] - current.vertices[4, 2])
        rows.append(dict(case=name, surface_minimum_mm=distance_mm,
                         direction_status=receipt["direction_status"],
                         corresponding_centre_gap_mm=signed_gap_mm))
    return rows


def crease_control(np):
    # A healthy V-shaped cross-section z=0.4 |x|. Heights are along Z, in millimetres.
    x0 = 0.5
    healthy_z = 0.4 * x0

    def fit(sample_x):
        x = np.array(sample_x, dtype=float)
        design = np.column_stack((np.ones(len(x)), x, x**2))
        coeff, _, rank, _ = np.linalg.lstsq(design, 0.4 * np.abs(x), rcond=None)
        assert rank == 3
        return float(np.dot(coeff, [1, x0, x0**2]))

    both = fit([-3, -2, -1, 1, 2, 3]) - healthy_z
    same = fit([1, 2, 3]) - healthy_z
    # Independent exact solutions on both sides and on one linear side.
    assert math.isclose(both, float(Fraction(41, 245)), abs_tol=1e-12)
    assert abs(same) < 1e-12
    return dict(healthy_z_mm=healthy_z, sample_x_mm=x0,
                apparent_gap_crossing_fold_mm=both, apparent_gap_same_side_mm=same)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--site-packages", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    site = args.site_packages.resolve(strict=True)
    sys.path.insert(0, str(site))
    import numpy as np
    from human_eye_module1_operators import MeshEntity3D
    from human_eye_plugin import surface_proximity

    source = Path(surface_proximity.__file__).resolve(strict=True)
    assert source == site / "human_eye_plugin" / "surface_proximity.py"
    results = dict(release=site.parent.name,
                   loaded_kernel_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
                   numpy_version=np.__version__,
                   distance_controls=distance_controls(np, MeshEntity3D, surface_proximity.measure_surface_proximity),
                   crease_control=crease_control(np))
    encoded = json.dumps(results, indent=2, allow_nan=False) + "\n"
    if args.output:
        args.output.write_bytes(encoded.encode("utf-8"))
    else:
        sys.stdout.write(encoded)


if __name__ == "__main__":
    main()
