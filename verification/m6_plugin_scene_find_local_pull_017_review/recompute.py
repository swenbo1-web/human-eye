"""Post-trial, read-only reconstruction from the sealed 017 renderer and detector inputs."""
import hashlib
import json
from pathlib import Path
import sys

import numpy as np
from PIL import Image


RAW = Path("D:/HumanEye/runs/M6-PLUGIN-SCENE-FIND-LOCAL-PULL-017")
HD = RAW.with_name(RAW.name + "-REVIEW") / "BLIND_HD"
SOURCE = Path("D:/CodexStorage/worktrees/m6-model-selection/hefe/verification/m6_plugin_scene_find_local_pull_017")
sys.path.insert(0, str(SOURCE / "scene_detector"))
import geometry as detector


def read(path):
    return json.loads(path.read_bytes())


def sha(path):
    with path.open("rb") as src:
        return hashlib.file_digest(src, "sha256").hexdigest()


def inventory():
    path = RAW / "RAW_INVENTORY.json"
    rows = read(path)["files"]
    assert len({r["relative"] for r in rows}) == len(rows)
    for row in rows:
        file = RAW / row["relative"]
        assert file.stat().st_size == row["bytes"] and sha(file) == row["sha256"]
    return {"entries": len(rows), "bytes": sum(r["bytes"] for r in rows), "index_sha256": sha(path)}


def outline():
    root = RAW / "scene"
    truth = read(root / "private/TRUTH.json")
    multi, base = (truth["state_to_slot"][s] for s in ("multi", "baseline"))
    def geometry_at(slot):
        return np.load(root / "private" / slot / "native.npz")["world"]
    def samples(slot):
        raw_folder = root / "runtime/live_engineering_001" / slot / "B/human_eye_scene_native"
        return np.load(next(raw_folder.glob("*/*/SURFACES.npz")))
    world = geometry_at(multi)
    height, views = detector.views(world)
    assert (height, views) == detector.views(geometry_at(base))
    region = np.load(root / "private/build/DOMAIN.npz")["d1"]
    report = {}
    with samples(multi) as now, samples(base) as prev:
        depths = {a: now[f"depth_{a}"] for a in views}
        alignment = {a: np.abs(now[f"normal_{a}"] @ (-v.back)) for a, v in views.items()}
        candidates = detector.scan(depths, alignment, views, height)
        overlaps = 0
        for a, v in views.items():
            projected = np.array([v.project(p)[:2] for p in world[region]])
            lo, hi = projected.min(axis=0), projected.max(axis=0)
            other = a if a in (0, 180) else -a
            raw = detector.raw_silhouette(depths[a], depths[other], v, height)
            for c in raw:
                overlaps += int(any(np.all(rc >= lo - 1) and np.all(rc <= hi + 1)
                                    for rc in np.asarray(c["grid_samples"])))
            if a not in (0, 25, -25):
                continue
            own, left, right = detector.supported_edges(np.isfinite(depths[a]))
            peer, pl, pr = detector.supported_edges(np.isfinite(depths[other]))
            good = own & peer & ((right - left) > 9) & ((pr - pl) > 9)
            assert lo[1] > v.width / 2
            row = np.arange(v.height)
            target_rows = (row >= np.floor(lo[0])) & (row <= np.ceil(hi[0]))
            target = target_rows & own & (right >= np.floor(lo[1]) - 1) & (right <= np.ceil(hi[1]) + 1)
            mirror_px = right - (v.width - 1 - pl)
            local_px = detector.smooth_rows(mirror_px, good, 2, 14)
            min_px = detector.MIN_LOCAL_SILHOUETTE * height / v.step
            old_hit, _, old_right = detector.supported_edges(np.isfinite(prev[f"depth_{a}"]))
            moved = target & old_hit & (right != old_right)
            report[str(a)] = {
                "true_projected_row_range": [float(lo[0]), float(hi[0])],
                "envelope_rows": int(target.sum()),
                "rows_differing_from_normal": int(moved.sum()),
                "maximum_raw_edge_displacement_px": int(abs(right - old_right)[moved].max(initial=0)),
                "maximum_current_only_mirror_contrast_px": float(abs(local_px[target]).max()),
                "current_only_gate_px": float(min_px),
                "rows_passing_mirror_gate": int((target & good & (abs(local_px) >= min_px)).sum()),
            }
    case = read(root / "private/engineering_score_001_r1/RESULT.json")["source_cases"]["multi"]
    assert len(candidates) == read(Path(case["native"]["path"]))["raw_candidate_regions"]
    wire = read(root / "runtime/live_engineering_001/INDEPENDENT_WIRE_AUDIT.json")
    calls = next(c["scene"]["calls"] for c in wire["cases"] if c["slot"] == multi and c["arm"] == "B")
    return {"pre_rank_outline_candidates": sum(c["kind"] == "localized_outline_turn" for c in candidates),
            "all_raw_candidates": len(candidates), "all_view_outline_support_overlapping_leg_box": overlaps,
            "registered_views": report, "final_refs": len(calls) - 1, "brief_text_bytes": calls[0]["mcp_text_bytes"],
            "brief_ms": calls[0]["client_ns"] / 1e6, "all_text_bytes": sum(c["mcp_text_bytes"] for c in calls),
            "all_png_bytes": sum(c.get("image", {}).get("png_bytes", 0) for c in calls)}


def portrait():
    wind = RAW / "wind"
    base = wind / "fixture/generation_001/audit_reopened"
    result_dir = wind / "presentation_private/inspection_r1/wind_s01/reopen"
    with np.load(base / "NATIVE.npz") as initial, np.load(result_dir / "EVALUATED.npz") as final:
        assert np.array_equal(initial["source_ids"], final["source_ids"])
        delta = final["vertices_world"] - initial["vertices_world"]
    frames = read(base / "RESULT.json")["frames"]
    def max_motion(role, width):
        cam = frames[role]
        basis = np.asarray(cam["world_camera"])[:3, :2]
        return float(np.linalg.norm(delta @ basis, axis=1).max() * width / cam["scale"])
    masks = np.load(wind / "presentation_private/SCOPE_MASKS.npz")
    moved = np.any(delta != 0, axis=1)
    files = {}
    for role in ("portrait", "target_angle"):
        for which in ("before", "1"):
            path = HD / f"{role}_{which}.png"
            expected = read(HD / f"render_{which}.json")["views"][role]
            assert expected["world_camera"] == frames[role]["world_camera"] and sha(path) == expected["png_sha256"]
            with Image.open(path) as img:
                img.verify()
                files[path.name] = {"size": list(img.size), "sha256": expected["png_sha256"]}
    return {"effective_moved": int(moved.sum()), "maximum_movement_mm": float(np.linalg.norm(delta, axis=1).max() * 1000),
            "outside_target": int((moved & masks["outside_target_neighborhood"]).sum()),
            "opposite_eye": int((moved & masks["opposite_neighborhood"]).sum()),
            "old_portrait_visible_vertex_shift_px_at_312": max_motion("portrait", 312),
            "new_portrait_vertex_shift_px_at_2880_before_crop": max_motion("portrait", 2880),
            "new_oblique_vertex_shift_px_at_2160_before_crop": max_motion("target_angle", 2160),
            "files": files}


if __name__ == "__main__":
    result = {"raw": inventory(), "post_trial_leg_replay": outline(), "anonymous_delivered_geometry": portrait()}
    assert result["post_trial_leg_replay"]["all_view_outline_support_overlapping_leg_box"] == 0
    Path(__file__).with_name("RESULTS.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8", newline="\n")
