"""Independently certify the frozen guide pixels and their useful axial intervals."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

from truth026 import details, pin, read, write


def interval(rows, target, views):
    # Pixel transforms are independently sampled in Blender with world_to_camera_view.
    # The camera is orthographic, so the finite-difference lever is affine.
    lower, upper = -np.inf, np.inf
    for view in views:
        pixel = rows["start_pixels"][view]
        slopes = rows["axial_shift_px_per_mm"][view]
        for start, slope, goal in zip(pixel, slopes, target[view], strict=True):
            if abs(slope) < 1e-6:
                if abs(goal-start) > .5:
                    return None
                continue
            endpoints = sorted(((goal-.5-start)/slope, (goal+.5-start)/slope))
            lower, upper = max(lower,endpoints[0]), min(upper,endpoints[1])
    return [float(lower), float(upper)] if lower <= upper and np.isfinite([lower, upper]).all() else None


def check(public, private):
    public, private = read(public), read(private)
    assert public["id"] == private["id"]
    for key in ("asset", "registration", "visual", "sparse_targets"):
        assert public[key] == pin(public[key]["path"])
    guide_rows = read(public["sparse_targets"]["path"])["guides"]
    visual = read(public["visual"]["path"])
    registration = read(public["registration"]["path"])
    actual = details(private["native_before"])
    assert registration == actual["registration"]
    exact = actual["guide_evidence"]["points"]
    result = []
    for guide in guide_rows:
        assert guide["registration"]["geometry_sha256"] == actual["geometry_sha256"] == public["base_geometry_sha256"]
        canonical = json.dumps(registration, sort_keys=True, allow_nan=False, separators=(",",":")).encode()
        assert guide["registration"]["registration_sha256"] == hashlib.sha256(canonical).hexdigest()
        assert 1 <= len(guide["points"]) == len(exact) <= 3
        points = []
        for guide_point, native in zip(guide["points"], exact, strict=True):
            assert guide_point["triangle"] == native["triangle"] and guide_point["barycentric"] == native["barycentric"]
            goal = guide_point["target_pixels"]
            both = interval(native, goal, ("front", "target_angle"))
            front = interval(native, goal, ("front",))
            for view in ("front","target_angle"):
                crop = visual["views"][view]["crop"]
                start = np.asarray(native["start_pixels"][view])
                full = np.asarray(native["views"][view]["full_current"])
                assert np.allclose(start + crop[:2], full, atol=1e-8, rtol=0)
                assert np.all(start >= 0) and np.all(start < np.subtract(crop[2:],crop[:2]))
                assert np.all(np.mod(np.asarray(goal[view])*8,1)==0)
            if guide["target_id"]=="guide":
                assert front is None or front[1]-front[0] > 10.0
                assert both is not None and both[1]-both[0] <= .21
                priority = native["desired_operator_step_mm"]
                assert both[0] <= priority <= both[1]
                quantization = float(max(abs(a-b) for role in ("front","target_angle")
                    for a,b in zip(goal[role], native["exact_target_pixels"][role], strict=True)))
                assert quantization <= .0625
            else:
                quantization = None
            side = native["views"]["portrait"]["screen_side"]
            character = visual["sides"][side]
            points.append(dict(triangle=native["triangle"], measured_target_mm=native["desired_operator_step_mm"],
                               two_view_axial_interval_mm=both, front_only_axial_interval_mm=front,
                               quantization_max_residual_px=quantization,
                               observed_image_side=side, registered_subject_side=character,
                               portrait_pixel=native["views"]["portrait"]["full_current"],
                               leverage_px_per_mm=native["axial_shift_px_per_mm"]))
        if guide["target_id"] == "contradictory":
            assert points[0]["two_view_axial_interval_mm"] is None
        result.append(dict(id=guide["target_id"],points=points))
    return dict(id=public["id"], validations=result, envelope="Pixel units unresized source crop top-left; independent native Blender camera rays at the locked image size. Keep exact intervals private until candidate decisions are sealed.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument("--public", type=Path, required=True)
    parser.add_argument("--private", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(write(args.output, check(args.public,args.private))))
