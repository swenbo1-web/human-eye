"""Recheck the three 048 meshes, measured cross-sections and ordinary plugin replies."""
import argparse
import hashlib
import json
from itertools import combinations
from pathlib import Path

import numpy as np

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-OPPOSITE-EYE-048")
INVENTORY_SHA = "80b2f2647219e495f61c71f1dac20fe3df9ae88cbc3a71b68a83cd798f77846d"


def read(path):
    return json.loads(path.read_bytes())


def digest(path):
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def close(actual, expected, tol=2e-6):
    np.testing.assert_allclose(actual, expected, rtol=0, atol=tol)


class FrontSurface:
    """Intersect the native triangles along the registered +X viewing direction."""

    def __init__(self, world, faces):
        self.tris = world[faces]
        self.low = self.tris.min(axis=1)
        self.high = self.tris.max(axis=1)

    def depth(self, y, z):
        lo, hi = self.low, self.high
        pad = 1e-10
        rows = np.flatnonzero((lo[:, 1] <= y + pad) & (hi[:, 1] >= y - pad)
                              & (lo[:, 2] <= z + pad) & (hi[:, 2] >= z - pad))
        hits = []
        for row in rows:
            a, b, c = self.tris[row]
            edges = np.stack((b[1:] - a[1:], c[1:] - a[1:]), axis=1)
            if abs(np.linalg.det(edges)) < 1e-17:
                continue
            u, v = np.linalg.solve(edges, np.array([y, z]) - a[1:])
            if min(u, v, 1 - u - v) >= -1e-7:
                hits.append(a[0] + u * (b[0] - a[0]) + v * (c[0] - a[0]))
        return max(hits)

    def center_sag(self, y, z, half=.0035):
        return 1000 * ((self.depth(y - half, z) + self.depth(y + half, z)) / 2 - self.depth(y, z))

    def extrema(self, y, z, half=.0035):
        """The visible depth is the upper envelope of the triangle-plane intersections."""
        left, right = y - half, y + half
        rows = np.flatnonzero((self.low[:, 2] <= z) & (self.high[:, 2] >= z)
                              & (self.low[:, 1] <= right) & (self.high[:, 1] >= left))
        segments = []
        cuts = {left, y, right}
        for row in rows:
            points = []
            for a, b in combinations(self.tris[row], 2):
                if a[2] == b[2] or not min(a[2], b[2]) <= z <= max(a[2], b[2]):
                    continue
                pos = a + (z - a[2]) / (b[2] - a[2]) * (b - a)
                points.append((pos[1], pos[0]))
            if len(points) < 2:
                continue
            (ya, xa), (yb, xb) = min(points), max(points)
            low, high = max(ya, left), min(yb, right)
            if high - low < 1e-12:
                continue
            slope = (xb - xa) / (yb - ya)
            intercept = xa - slope * (ya - y)
            segments.append((low, high, slope, intercept))
            cuts.update((low, high))
        for first, second in combinations(segments, 2):
            lo, hi = max(first[0], second[0]), min(first[1], second[1])
            dm = first[2] - second[2]
            if lo < hi and abs(dm) > 1e-12:
                cross = y + (second[3] - first[3]) / dm
                if lo < cross < hi:
                    cuts.add(cross)
        offsets = np.array(sorted(cuts))
        depths = np.array([self.depth(point, z) for point in offsets])
        residual = 1000 * (depths - np.interp(offsets, [left, right], [depths[0], depths[-1]]))
        return {"deepest_mm": float(-residual.min()), "outward_peak_mm": float(residual.max()),
                "outward_peak_lateral_mm": float(1000 * (offsets[residual.argmax()] - y))}


def fit_reference(anchors, pixel):
    def axes(side):
        points = anchors[side]
        origin = np.array(points["nasal"]["pixel"])
        delta = np.array(points["temporal"]["pixel"]) - origin
        length = np.linalg.norm(delta)
        along = delta / length
        down = np.array([-along[1], along[0]]) * np.sign(along[0])
        return origin, along, down, length
    to, tx, ty, tw = axes("target")
    ro, rx, ry, rw = axes("reference")
    relative = pixel - to
    return ro + rx * ((relative @ tx) / tw * rw) + ry * (relative @ ty)


def verify(root):
    manifest = root / "RAW_INVENTORY.json"
    assert digest(manifest) == INVENTORY_SHA
    inventory = read(manifest)
    files = inventory["files"]
    assert len({row["relative"] for row in files}) == len(files) == 393
    for row in files:
        path = (root / row["relative"]).resolve()
        assert path.is_relative_to(root.resolve())
        assert path.stat().st_size == row["bytes"] and digest(path) == row["sha256"]

    inputs = read(root / "INPUTS.json")
    plan = read(root / "registration/FROZEN.json")
    binding = read(root / "registration/BASELINE_BINDING.json")
    measured = read(root / "registration/MEASUREMENT.json")
    variants = read(root / "registration/DETAIL.json")
    camera = inputs["registered_front_camera"]
    matrix = np.array(camera["world_camera"])
    dim = np.array(camera["resolution"])
    step = camera["scale"] / dim[0]
    def pixel_yz(pixel):
        uv = (np.array(pixel) - dim / 2) * [step, -step]
        return (matrix[:3, 3] + matrix[:3, :2] @ uv)[1:]
    reg = inputs["registration"]
    center = np.array(reg["point_world"])
    screen = dim / 2 + ((center - matrix[:3, 3]) @ matrix[:3, :2]) / step * [1, -1]
    centers = {"target": center[1:], "reference": pixel_yz(fit_reference(plan["anchors"], screen))}
    close(centers["reference"], binding["yz_world"]["reference"], 1e-9)
    errors = [np.linalg.norm(fit_reference(plan["anchors"], np.array(row["target"])) - row["reference"])
              for row in plan["holdout_lower_rim"]]
    close(max(errors), measured["registration_holdout_max_pixels"])
    rows_by_stage = {}
    ray_count = 0
    maximum_ray_error = 0.0
    for stage, directory in (("base", "ordinary_base_002"), ("subtle", "ordinary_subtle_001"),
                             ("light", "ordinary_light_001")):
        reopened = read(root / "native" / stage / "NATIVE.json")
        assert not reopened["occluder_arrays"] and reopened["units_m"] == 1
        assert digest(Path(reopened["source"]["path"])) == reopened["source"]["sha256"]
        with np.load(root / "native" / stage / "NATIVE.npz", allow_pickle=False) as data:
            world, faces = data["world"], data["triangles"]
            if stage == "base":
                initial, initial_faces = world.copy(), faces.copy()
            assert np.array_equal(initial_faces, faces)
        surf = FrontSurface(world, faces)
        if stage == "base":
            skin_path = read(root / "native_layer_continuity/RESULT.json")["same_edge_native_path"]
            for a, b in zip(skin_path, skin_path[1:]):
                assert len(set(faces[a]).intersection(faces[b])) == 2
            shifts = binding["registered_reference_center_sag_25_shift_samples"]
            corners = variants["corner_variants"]
            assert len(shifts) == 25 and len(corners) == 256
            reference_sags = []
            for sample in shifts + corners:
                px = sample["pixel"] if "pixel" in sample else sample["pixels"]
                sg = surf.center_sag(*pixel_yz(px))
                close(sg, sample["sag_mm"])
                reference_sags.append(sg)
        sg = {label: surf.center_sag(*point) for label, point in centers.items()}
        excess = sg["target"] - sg["reference"]
        stage_data = measured["stages"][stage]
        for side in centers:
            close(sg[side], stage_data["profiles"][side]["center_sag_mm"])
        close(excess, stage_data["profiles"]["nominal_target_excess_sag_mm"])
        extrema = surf.extrema(*centers["target"])
        close(extrema["deepest_mm"], stage_data["profiles"]["target"]["deepest_sag_mm"])
        close(extrema["outward_peak_mm"], stage_data["profiles"]["target"]["maximum_outward_above_own_chord_mm"])
        close(extrema["outward_peak_lateral_mm"], variants["stages"][stage]["peak_toward_temple_offset_mm"])
        points = read(root / "registration" / (stage.upper() + "_POINTS.json"))
        masks = []
        for side in centers:
            mask = np.array([[point["status"] == "measured" for point in row] for row in points[side]])
            masks.append(mask & mask[:, [0]] & mask[:, [-1]])
        common = int((masks[0] & masks[1]).sum())
        samples = int(mask.size)
        assert common == stage_data["patch"]["both_rowchord_certified"] and samples == 377
        assert common / samples < plan["regions"]["patch_min_common_fraction"]

        moves = (world != initial).any(axis=1)
        left = initial[:, 1] <= inputs["reference_side_motion_only_world_y_cut"]
        eligible = np.isin(np.arange(len(world)), reg["transition_vertices"])
        assert left.sum() == 12882 and not moves[left | ~eligible].any()
        for hard in reg["hard_regions"].values():
            assert not moves[hard].any()
        slot = root / "ordinary" / directory / stage
        body = read(slot / "TARGET_PROFILE.json")["body"]["local_profile"]["sections"]["horizontal_radius_div_2"]
        close(sg["target"], body["after"]["center_sag_mm"], tol=0.00004)
        source = read(slot / "REFERENCE_OBSERVE.json")
        assert not source["is_error"] and source["body"]["source_mapping"]["submesh_to_source_triangle_indices"] == [16730]
        refusal = read(slot / "REFERENCE_MEASURE.json")
        assert refusal["is_error"] and not refusal["body"]["executed"]
        ordinary = read(slot / "RESULT.json")
        assert ordinary["real_preview_attempts"] == 0 and ordinary["save_calls"] == 0
        rays = read(root / "bilateral_native_rays" / stage / "RAYS.json")["rows"]
        for ray in rays:
            assert ray["hit"] and ray["actual_owner"] == reg["object_name"] and ray["actual_polygon"] in ray["native_polygons"]
            assert ray["distance_error_mm"] <= plan["uncertainty"]["point_ray_position_tolerance_mm"]
        maximum_ray_error = max(maximum_ray_error, max(ray["distance_error_mm"] for ray in rays))
        ray_count += len(rays)
        pad = plan["uncertainty"]["numerical_resolution_mm"]
        rows_by_stage[stage] = {"center_sag_mm": sg, "excess_mm": excess,
                                "sampled_excess_range_mm": [sg["target"] - max(reference_sags) - pad,
                                                            sg["target"] - min(reference_sags) + pad],
                                "target": extrema, "paired_samples": common, "samples": samples,
                                "moved_vertices": int(moves.sum()), "ordinary_reference_error": refusal["body"]["error"]}
    assert ray_count == 312
    return {"inventory_sha256": INVENTORY_SHA, "files": len(files), "archive_bytes": inventory["file_bytes"],
            "landmark_holdout_max_px": max(errors), "same_skin_path_faces": len(skin_path),
            "blender_ray_count": ray_count, "max_original_ray_error_mm": maximum_ray_error, "stages": rows_by_stage}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    report = json.dumps(verify(args.root), indent=2, ensure_ascii=False) + "\n"
    if args.output:
        with args.output.open("x", encoding="utf-8", newline="\n") as handle:
            handle.write(report)
    else:
        print(report)
