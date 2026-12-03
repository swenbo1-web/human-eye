"""Score the frozen face crop and hard boxes using withheld geometry after ordinary calls."""

from time import perf_counter_ns

import numpy as np

from run065 import ROOT, need, pin, put, read


def screen_counts(world, settings):
    camera = np.asarray(settings["camera_matrix"])
    size = np.asarray(settings["resolution"])
    frame_axes = camera[:3, :2]
    need(np.max(np.abs(frame_axes.T @ frame_axes - np.eye(2))) < 1e-5, "camera is not orthonormal")
    pixel = size / 2 + (world - camera[:3, 3]) @ frame_axes * [1, -1] / (settings["orthographic_scale"] / max(size))

    def inside(rect):
        return np.all((pixel >= rect[:2]) & (pixel < rect[2:]), axis=1)

    in_crop = inside(settings["crop"])
    within_box = {row["anatomy"]: inside(row["rect"]) & in_crop for row in settings["protected_rects"]}
    hard_exclusion = np.logical_or.reduce(list(within_box.values()))
    return {"points": len(world), "inside_crop": int(in_crop.sum()),
            "inside_protected_rectangles": int(hard_exclusion.sum()),
            "inside_crop_outside_protected_rectangles": int((in_crop & ~hard_exclusion).sum()),
            "by_box_allowing_overlap": {name: int(mask.sum()) for name, mask in within_box.items()},
            "screen_bbox_xyxy": [*pixel.min(axis=0).tolist(), *pixel.max(axis=0).tolist()]}


if __name__ == "__main__":
    start = perf_counter_ns()
    frozen_path = ROOT / "face/intake/FROZEN_CASES_001.json"
    frozen = read(frozen_path)
    grid = ROOT.with_name("M6-PLUGIN-REFINE-OPPOSITE-EYE-048") / "registration/BASE_POINTS.json"
    eye = [cell["front"]["world"] for row in read(grid)["target"] for cell in row
           if cell.get("status") == "measured" and cell.get("front") and cell["front"].get("owner") == "subject"]
    source = ROOT.with_name("M6-PLUGIN-DENT-REPAIR-022") / "fixture_face/private_scoring"
    geometry, targets = source / "before_damaged/GEOMETRY.npz", source / "PRIVATE_NATIVE_TARGETS.npz"
    with np.load(geometry, allow_pickle=False) as mesh, np.load(targets, allow_pickle=False) as target:
        points = mesh["points"][target["native_damage_mask"]]
        face = points @ mesh["matrix"][:3, :3].T + mesh["matrix"][:3, 3]
    result = {"qualification": "camera projection of withheld material points; this does not establish first-hit visibility",
              "pins": [pin(path) for path in (frozen_path, grid, geometry, targets)],
              "fengchi": screen_counts(np.asarray(eye), frozen["fengchi_v21_face"]["case"]["settings"]),
              "controlled_face": screen_counts(face, frozen["controlled_face_current"]["case"]["settings"])}
    result["wall_ns"] = perf_counter_ns() - start
    put(ROOT / "private_score/FROZEN_SCOPE_SCORE_001.json", result)
