"""Verify the ordinary independent image worker on the previously saved 076 states."""
from pathlib import Path
import os
import sys
from time import perf_counter_ns

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from render077 import BLENDER, PREVIOUS, ROOT, _modules, _require_file, _run_blender, load, receipt, write


def worker(job_path, folder):
    import bpy

    job = load(job_path)
    original = Path(_require_file(job["source"])["path"])
    native, visual, _coarse = _modules()
    scene = bpy.context.scene
    obj = scene.objects[job["object_name"]]
    mesh = native.mesh_read(obj)
    expected = job["expected_geometry"]
    if mesh.geometry() != expected:
        raise ValueError("ordinary review visual preflight geometry differs")
    _objects, appearance, _identity = visual.context(scene, obj, expected)
    config = job["visual"]
    visual.validate(config)
    began = perf_counter_ns()
    data, process = visual._independent_render(config, original, visual._file_pin(original), obj.name, expected,
        appearance, folder, ("portrait", "closeup"), began+45_000_000_000)
    _require_file(job["source"])
    write(folder/"NEUTRAL.json", {"pid": os.getpid(), "frames": data["frames"], "worker": process, "geometry_sha256": expected,
        "wall_ns": perf_counter_ns()-began})


def compare(before, draft):
    from PIL import Image

    rows = {}
    for role in ("portrait", "closeup"):
        first_frame, second_frame = (stage["frames"][role] for stage in (before, draft))
        if first_frame["camera"] != second_frame["camera"]:
            raise ValueError("ordinary neutral before and draft used different cameras")
        images = []
        for row in (first_frame, second_frame):
            path = Path(row["path"])
            assert receipt(path)["sha256"] == row["sha256"]
            with Image.open(path) as pixels:
                images.append(np.asarray(pixels.convert("RGB"), dtype=np.int16))
        difference = np.max(np.abs(images[0] - images[1]), axis=-1)
        rows[role] = {"width": int(difference.shape[1]), "height": int(difference.shape[0]),
                      "max_delta": int(difference.max()), "pixels_delta_at_least_four": int((difference >= 4).sum()),
                      "changed_pixels": int((difference > 0).sum())}
        if rows[role]["pixels_delta_at_least_four"] < 100:
            raise ValueError("ordinary neutral image worker has no discernible 076 preflight signal")
    return rows


def run(output):
    output.mkdir(exist_ok=False)
    previous = PREVIOUS/"p"/"c02"/"continuous"
    result = load(previous/"RESULT.json")
    configs = [load(p)["config"] for p in (previous/"delivery").rglob("RENDER_REQUEST.json")
               if "closeup" in load(p)["roles"]]
    if not configs or any(c != configs[0] for c in configs):
        raise ValueError("old preflight cameras were not identical")
    config = {**configs[0], "neutral_studio": True}
    stages = {}
    for name, file_field, image_role in (("before", "current", "closeup_before"),
                                          ("preview", "delivery", "closeup_preview")):
        leaf = output/name
        leaf.mkdir()
        job = {"source": result[file_field], "object_name": "Registered surface",
               "expected_geometry": result["pictures"][image_role]["geometry"], "visual": config}
        process = _run_blender(BLENDER, job, leaf, 65, worker=Path(__file__), required_result="NEUTRAL.json")
        stages[name] = {**load(leaf/"NEUTRAL.json"), "launcher": process}
    write(output/"RESULT.json", {"previous": receipt(previous/"RESULT.json"),
        "purpose": "ordinary independent-render worker preflight, prior draft only",
        "render_results": stages, "png_checks": compare(stages["before"], stages["preview"])})


if __name__ == "__main__":
    if "--" in sys.argv:
        worker(*map(Path, sys.argv[sys.argv.index("--")+1:]))
    else:
        run(ROOT / (sys.argv[1] if len(sys.argv) > 1 else "neutral_review_preflight"))
