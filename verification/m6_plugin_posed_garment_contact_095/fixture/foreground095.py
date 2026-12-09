"""Keep the original obstructed reading and exercise a verified genuinely first foreground."""
import json
from pathlib import Path
import sys

import bpy
import numpy as np


sys.path.insert(0, str(Path(__file__).resolve().parent))
from stage095 import RAW, SHORT, add_foreground, pin, save
from render095 import one_frame
from oracle095 import case_score


def stage(release, output):
    output.mkdir()
    public = json.loads((release / "PUBLIC.json").read_bytes())
    original = public["cases"]["midpose"]
    source_file = Path(original["blend"]["path"])
    assert pin(source_file) == original["blend"]
    plan = json.loads((RAW / "frozen/MIDPOSE_CONTROL.json").read_bytes())
    anchor = np.asarray(plan["states"]["49.5"]["classified_witness"]["world_m"])
    bpy.ops.wm.open_mainfile(filepath=str(source_file), load_ui=False)
    scene = bpy.context.scene
    scene.frame_set(49)
    add_foreground(anchor, original["views"], depth=.15)
    out = output / "INPUT.blend"
    assert bpy.ops.wm.save_as_mainfile(filepath=str(out), copy=True, compress=True) == {"FINISHED"}
    bpy.ops.wm.open_mainfile(filepath=str(out), load_ui=False)
    repaired = {**original, "blend": pin(out), "samples": list(SHORT), "schedule": list(SHORT), "replay_range": [49, 50]}
    with np.load(repaired["registration"]["path"], allow_pickle=False) as data:
        faces = {role: data[role + "_polygons"].tolist() for role in ("sleeve", "arm")}
    photos = output / "photos"
    photos.mkdir()
    repaired["photos"] = {str(f): one_frame(photos, bpy.context.scene, repaired, f, faces) for f in SHORT}
    safe = output / "private"
    safe.mkdir()
    result = case_score(repaired, safe)
    cross = result["frames"]["49.5"]["strict_crossings"]
    rays = [row["actual_camera_first_layer"]["front"] for pair in cross for row in pair["edge_proofs"]]
    assert len(cross) == 7 and all(row["first_object"] == "Foreground" for row in rays)
    assert all(repaired["photos"][str(f)]["front"]["pose_sha256"] == original["photos"][str(f)]["front"]["pose_sha256"]
               for f in SHORT)
    assert pin(source_file) == original["blend"]
    save(safe / "SCORE.json", result)
    save(output / "PUBLIC.json", {"case": repaired, "prior_foreground": public["cases"]["occluded"]["blend"]})


if __name__ == "__main__":
    release, output = (Path(arg).resolve() for arg in sys.argv[sys.argv.index("--") + 1:])
    assert release.parent == RAW.resolve() and output.parent == RAW.resolve()
    stage(release, output)
