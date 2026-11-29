"""Post-trial diagnostic on the archived 017 grids. Prints the raw per-view counts."""
import hashlib
import json
import sys
from pathlib import Path
from unittest.mock import patch

import numpy as np

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-SCENE-FIND-LOCAL-PULL-017/scene")
SOURCE = Path("D:/CodexStorage/worktrees/m6-model-selection/hefe/verification/m6_plugin_scene_find_local_pull_017/scene_detector")
sys.path.insert(0, str(SOURCE))
import geometry

CASES = {"ordinary": "u3987cdfb6677", "with_two_changes": "ud60bbde51fa4"}
COMMON_ANGLES = (0, 25, -25)


def extract_candidates(grids, views, height, span):
    smooth = geometry.smooth_rows

    def with_span(values, valid, near, wide):
        return smooth(values, valid, near, wide * span)

    with patch.object(geometry, "smooth_rows", with_span):
        return {
            yaw: geometry.raw_silhouette(grids[yaw], grids[yaw if yaw in (0, 180) else -yaw], view, height)
            for yaw, view in views.items()
        }


def main():
    worlds, grids, hashes = {}, {}, {}
    for label, slot in CASES.items():
        folder = ROOT / "runtime/live_engineering_001" / slot / "B/human_eye_scene_native"
        panel, = folder.glob("*/*/SURFACES.npz")
        with panel.open("rb") as data:
            hashes[label] = hashlib.file_digest(data, "sha256").hexdigest()
        with np.load(panel) as data:
            grids[label] = {yaw: data[f"depth_{yaw}"] for yaw in geometry.ANGLES}
        with np.load(ROOT / "private" / slot / "native.npz") as data:
            worlds[label] = data["world"]
    height, views = geometry.views(worlds["with_two_changes"])
    assert (height, views) == geometry.views(worlds["ordinary"])
    all_candidates = {
        (label, span): extract_candidates(grids[label], views, height, span)
        for span in (1, 2) for label in CASES
    }

    # The normal/deformed difference and private patch below enter only the post-trial score.
    with np.load(ROOT / "private/build/DOMAIN.npz") as data:
        leg = worlds["with_two_changes"][data["d1"]]
    results = {}
    for (label, span), candidates in all_candidates.items():
        match_counts = {}
        sample_count = 0
        for yaw in COMMON_ANGLES:
            projected = np.array([views[yaw].project(p)[:2] for p in leg])
            low, high = projected.min(axis=0) - 1, projected.max(axis=0) + 1
            right = {name: geometry.supported_edges(np.isfinite(arrays[yaw]))[2] for name, arrays in grids.items()}
            different = right["ordinary"] != right["with_two_changes"]
            hits = 0
            for candidate in candidates[yaw]:
                matches = 0
                for row, col in candidate["grid_samples"]:
                    rc = np.array([row, col])
                    if different[row] and col == right[label][row] and np.all(rc >= low) and np.all(rc <= high):
                        matches += 1
                if matches >= 3:
                    hits += 1
                    sample_count += matches
            match_counts[str(yaw)] = hits
        results[f"{label}_span{span}"] = {
            "whole_8view_entries": sum(map(len, candidates.values())),
            "common_3view_entries": sum(len(candidates[yaw]) for yaw in COMMON_ANGLES),
            "common_groups_at_leg": match_counts,
            "sampled_rows_in_qualified_leg_groups_across_views": sample_count,
        }
    print(json.dumps({"inputs": hashes, "result": results}, indent=2))


if __name__ == "__main__":
    main()
