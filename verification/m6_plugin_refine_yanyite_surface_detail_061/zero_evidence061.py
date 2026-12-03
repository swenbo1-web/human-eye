"""Compare the actual Blender zero-height realization to its native parent material surface."""
from hashlib import sha256
from pathlib import Path
import argparse
import json

import numpy as np
from PIL import Image


def read(path):
    return json.loads(path.read_bytes())


def pin(path):
    return {"path": str(path), "sha256": sha256(path.read_bytes()).hexdigest(), "bytes": path.stat().st_size}


def image_difference(baseline, derived, before_path, after_path):
    old, new = baseline["camera"], derived["camera"]
    if old != new or (baseline["clip_start"], baseline["clip_end"]) != (derived["clip_start"], derived["clip_end"]):
        raise ValueError("Incomparable real camera or clipping")
    old_pin, new_pin = pin(before_path), pin(after_path)
    if (old_pin["sha256"], new_pin["sha256"]) != (baseline["sha256"], derived["sha256"]):
        raise ValueError("Actual render bytes changed")
    with Image.open(before_path) as base, Image.open(after_path) as detail:
        if base.size != detail.size or base.size != tuple(old["full_resolution"]):
            raise ValueError("Original render pixels missing")
        initial = np.asarray(base.convert("RGB"), dtype=np.int16)
        reduced = np.asarray(detail.convert("RGB"), dtype=np.int16)
    maximum_channel = np.abs(initial - reduced).max(axis=2)
    y, x = np.nonzero(maximum_channel >= 4)
    return {"dimensions_px": list(base.size), "total_pixels": int(maximum_channel.size),
            "different_rgb_pixels": int(np.count_nonzero(maximum_channel)),
            "difference_at_least_4_of_255_pixels": len(x), "max_rgb_delta_255": int(maximum_channel.max()),
            "mean_max_rgb_delta_255": float(maximum_channel.mean()),
            "bounding_xyxy_at_least_4_of_255": [int(x.min()), int(y.min()), int(x.max()+1), int(y.max()+1)] if len(x) else None,
            "source": old_pin, "zero": new_pin}


def inspect(work):
    original, zero = work / "states/original", work / "states/zero"
    zero_result = read(work / "RESULT.json")
    lineage = read(work / "LINEAGE.json")
    if zero_result["actual_key_value"] != 0. or lineage["archive_rendered_uses"] != 0:
        raise ValueError("An enabled detail layer or coincident source mesh contaminated the zero state")
    with (np.load(original/"NATIVE.npz", allow_pickle=False) as base,
          np.load(zero/"NATIVE.npz", allow_pickle=False) as lv,
          np.load(work/"LINEAGE.npz", allow_pickle=False) as li):
        # Every new corner corresponds to the original triangle's barycentric stencil.
        parents = li["original_loop_ids"]
        weights = li["original_loop_weights"]
        expected = np.einsum("ij,ijc->ic", weights, base["world"][base["loop_vertices"][parents]])
        actual = lv["world"][lv["loop_vertices"]]
        deviations = np.linalg.norm(expected-actual, axis=1) * 1000.
        uv_expect = np.einsum("ij,ijc->ic", weights, base["loop_uvs"][parents]).astype(np.float32)
        exact_original = bool(np.array_equal(base["world"], lv["world"][li["original_vertices"]]))
        exact_uv = bool(np.array_equal(uv_expect, lv["loop_uvs"]) and np.array_equal(lv["loop_uvs"], lv["evaluated_uvs"]))
        exact_mats = bool(np.array_equal(base["polygon_material"][li["parent_polygon"]], lv["polygon_material"]))
        same_pose = bool(np.array_equal(base["matrix"], lv["matrix"]))
        native = {"max_parent_surface_error_mm": float(deviations.max()),
                  "native_position_tolerance_mm": 0.002, "parent_mapping_within_tolerance": bool(deviations.max() <= 0.002),
                  "untouched_original_control_points": len(li["original_vertices"]), "original_coords_bit_exact": exact_original,
                  "topology_lineage_polygon_count": len(li["parent_polygon"]), "world_pose_exact": same_pose,
                  "interpolated_uv_matches_real_uv_bit_exact": exact_uv, "source_material_slots_exact": exact_mats,
                  "old_authored_normals_present": "authored_normals" in base.files,
                  "zero_authored_normals_present": "authored_normals" in lv.files,
                  "derived_colored_shading_data": lineage["shading"]}
    old_images, new_images = read(original/"IMAGES.json"), read(zero/"IMAGES.json")
    images = {role: image_difference(old_images[role], new_images[role], original/(role+".png"), zero/(role+".png"))
              for role in ("front", "target_angle", "portrait")}
    numeric = all(native[k] for k in ("parent_mapping_within_tolerance", "original_coords_bit_exact", "world_pose_exact",
                                      "interpolated_uv_matches_real_uv_bit_exact", "source_material_slots_exact",
                                      "old_authored_normals_present", "zero_authored_normals_present"))
    return {"status": "geometry_pass_visual_requires_assessment" if numeric else "zero_geometry_failed",
            "source": pin(original/"NATIVE.npz"), "zero": pin(zero/"NATIVE.npz"), "lineage": pin(work/"LINEAGE.npz"),
            "geometry": native, "photos": images, "models": 0, "nonzero_activations": 0}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("work", type=Path)
    cli.add_argument("output", type=Path)
    args = cli.parse_args()
    proof = inspect(args.work)
    with args.output.open("x", encoding="utf-8") as out:
        json.dump(proof, out, ensure_ascii=False, indent=2)
    raise SystemExit(0 if proof["status"] == "geometry_pass_visual_requires_assessment" else 1)
