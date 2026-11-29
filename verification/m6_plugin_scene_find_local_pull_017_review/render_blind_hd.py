"""Render registered before/1 views from the actual saved models for human review."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys
from time import perf_counter

import bpy


EVIDENCE = Path("D:/HumanEye/runs/M6-PLUGIN-SCENE-FIND-LOCAL-PULL-017/wind")
RENDER_CODE = Path("D:/CodexStorage/worktrees/m6-model-selection/hefe/verification/m6_plugin_fengchi_native_refine_016")
INPUTS = {
    "before": (EVIDENCE / "fixture/generation_001/working/current.blend", "0cd714cd972ad89ea56d2d66cdba15f9f0802d943bc01185d7dd93dceab3b7a3"),
    "1": (EVIDENCE / "review/blind_001/1.blend", "c7b570ed7c92d75c49a19dd9ea8db8b471045fc2fa4b17ddbb28aa622dd5e404"),
}
# Pixel boundaries in the originally registered 720 x 720 cameras.
VIEWS = {
    "portrait": (4, (136, 76, 584, 588)),
    "target_angle": (3, (185, 200, 535, 516)),
}

sys.path.insert(0, str(RENDER_CODE))
import render_common as registered


def sha(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def main(label, destination):
    source_path, source_sha = INPUTS[label]
    assert Path(bpy.data.filepath).resolve() == source_path.resolve() and sha(source_path) == source_sha
    original = json.loads((EVIDENCE / "fixture/generation_001/audit_reopened/RESULT.json").read_bytes())["frames"]
    scene = bpy.context.scene
    objects = [o for o in scene.objects if o.type == "MESH" and not o.hide_render]
    result = {"label": label, "source_sha256": source_sha, "blender": bpy.app.version_string, "views": {}}
    with registered.studio() as (studio, camera):
        for obj in objects:
            studio.collection.objects.link(obj)
        studio.frame_set(scene.frame_current, subframe=scene.frame_subframe)
        studio.eevee.taa_render_samples = 48
        for role, (factor, bounds) in VIEWS.items():
            x0, y0, x1, y1 = bounds
            registered.SIZE = 720 * factor
            s = studio.render
            s.resolution_x = s.resolution_y = registered.SIZE
            s.use_border = s.use_crop_to_border = True
            s.border_min_x, s.border_max_x = x0 / 720, x1 / 720
            s.border_min_y, s.border_max_y = 1 - y1 / 720, 1 - y0 / 720
            out = destination / f"{role}_{label}.png"
            assert not out.exists()
            start = perf_counter()
            meta = registered.render_view(studio, camera, role, "material", out)
            assert meta["world_camera"] == original[role]["world_camera"] and meta["scale"] == original[role]["scale"]
            result["views"][role] = dict(meta, source_window=bounds, resolution_factor=factor,
                                         samples=studio.eevee.taa_render_samples, png_sha256=sha(out),
                                         elapsed_seconds=perf_counter() - start)
            print("Blind native render complete", out.name, flush=True)
    assert sha(source_path) == source_sha
    (destination / f"render_{label}.json").write_text(json.dumps(result, indent=2), encoding="utf-8")


if __name__ == "__main__":
    label, folder = sys.argv[sys.argv.index("--") + 1:]
    main(label, Path(folder))
