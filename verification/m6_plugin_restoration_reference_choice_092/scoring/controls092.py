"""Independently separate the frozen Lee bilateral shape and display-light effects."""
from hashlib import sha256
from pathlib import Path

import numpy as np
from PIL import Image

from freeze092 import LOCK, PRIVATE, exact, pin, read, save, assert_that
from score092 import read_geometry


def rgb(record):
    with Image.open(exact(record)) as image:
        out = np.asarray(image.convert("RGB"), dtype=np.int16)
    assert_that(out.shape == (1440, 1440, 3), "Not a complete native 1440 image")
    return out


def main():
    leak = read(LOCK)["lee"]
    look = [leak[key] for key in ("source", "known_history", "relit")]
    raw = [read_geometry(exact(source["arrays"])) for source in look]
    same = {key: np.array_equal(raw[1][key], raw[2][key], equal_nan=True) for key in
            ("current_mesh_xyz", "current_faces", "current", "peer_variants", "valid", "areas", "hard_protection")}
    assert_that(all(same.values()), "Relighting changed a frozen native array")
    assert_that(look[1]["cold_read"]["evaluated_corner_normals"] == look[2]["cold_read"]["evaluated_corner_normals"]
                 and look[1]["cold_read"]["material_assignment"] == look[2]["cold_read"]["material_assignment"]
                 and look[1]["cold_read"]["display"] != look[2]["cold_read"]["display"], "Cold lighting identity changed")
    changed = {}
    for view in ("front", "left", "right"):
        old, new = (rgb(entry["photos"][view]) for entry in look[1:])
        delta = np.abs(new - old).max(2)
        changed[view] = {"different_rgb_pixels": int(np.count_nonzero(delta)),
                         "peak_8bit_channel_difference": int(delta.max()),
                         "pixels_total": int(delta.size)}
    rows = np.asarray(leak["valid_target_stations"])
    sample = raw[0]
    nominal = sample["peer"][rows]
    actual = sample["current"][rows]
    variants = sample["peer_variants"][:, rows]
    paired = np.isfinite(nominal) & np.isfinite(actual)
    all_ways = np.isfinite(variants).all(axis=0) & np.isfinite(actual)
    diffs = actual[paired] - nominal[paired]
    center = leak["center"]["station"]
    center_spread = sample["current"][center] - sample["peer_variants"][:, center]
    assert_that(np.isfinite(center_spread).all(), "Original independent center expected side coverage")
    def ordinal(values):
        return dict.fromkeys(("minimum_U", "median_U", "maximum_U")) | dict(zip(
            ("minimum_U", "median_U", "maximum_U"), [float(np.min(values)), float(np.median(values)), float(np.max(values))],
            strict=True))
    result = {"scope": "Independent native archival read, distinct from ordinary 092 and actual model. These are descriptions of observed shapes.",
              "relit_native_fields_equal": same, "light_setup": [entry["cold_read"]["display"] for entry in look[1:]],
              "png_change_at_fixed_registered_camera": changed,
              "bilateral_damaged_case": {"sites": int(len(rows)), "nominal_both_eyes": int(paired.sum()),
                  "same_material_recovery": "not_proven_across_eyes", "peer_with_all_five_chart_variants": int(all_ways.sum()),
                  "current_minus_other_eye_own_observed_depth": ordinal(diffs),
                  "center_current_minus_nominal_other_U": float(center_spread[0]),
                  "center_current_minus_perturbed_other_U": ordinal(center_spread),
                  "restoration_direction": "unknown_without_same_side_history",
                  "scene_mm_per_U": 60.},
              "native_sources": [pin(exact(entry["arrays"])) for entry in look],
              "fixed_measurement": pin(LOCK)}
    path = PRIVATE / "LEE_READONLY_NATIVE_CONTROLS.json"
    save(path, result)
    print(pin(path))


if __name__ == "__main__":
    main()
