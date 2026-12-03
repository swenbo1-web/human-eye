"""Bind 067 frames to the identical real Wind and 066 tight Face files."""

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from time import perf_counter_ns as now


HERE = Path(__file__).resolve().parent
VERIFY = HERE.parents[1]
REPO = VERIFY.parent
ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-EYE-SURFACE-DAMAGE-DISCRIMINATION-067/vision")
OLD_ROOT = ROOT.parents[1] / "M6-PLUGIN-EYE-SURFACE-RECONSTRUCTION-066"
WIND_048 = ROOT.parents[1] / "M6-PLUGIN-REFINE-OPPOSITE-EYE-048/visual/front_registered_001/before/RENDERED.json"
FACE_065 = ROOT.parents[1] / "M6-PLUGIN-REGIONAL-MODELING-DIAGNOSIS-065/face/intake/FROZEN_CASES_001.json"
OLD_FRAMES = OLD_ROOT / "vision/rasters/physical_003/SUMMARY.json"
OLD_REPAIR = OLD_ROOT / "fixtures/frozen_002/inputs/PUBLIC.json"
SLOTS = {"s01": "wind", "s02": "face_tight", "s03": "face_normal", "s04": "face_normal"}
SIZE = 1440

sys.path.insert(0, str(VERIFY / "m6_plugin_refine_yanyite_patch_060"))
from open060 import BLENDER, dump, pin


def read(path):
    return json.loads(path.read_bytes())


def intakes(slot):
    old = read(OLD_REPAIR)["lanes"]
    faces = read(FACE_065)
    label = "fengchi_v21_face" if slot == "s01" else "controlled_face_normal"
    case = faces[label]["case"]
    return old[SLOTS[slot]]["asset"], case


def prepare(generation, slots):
    output = ROOT / "rasters" / generation
    output.mkdir(parents=True, exist_ok=False)
    receipts = {}
    archive = read(WIND_048)
    old_frames = read(OLD_FRAMES)["cases"]
    for slot in slots:
        asset, case = intakes(slot)
        source = Path(asset["path"])
        original = pin(source)
        assert all(original[key] == asset[key] for key in ("sha256", "bytes"))
        directory = output / slot
        directory.mkdir()
        local = directory / "input.blend"
        shutil.copyfile(source, local)
        settings = case["settings"]
        matrix = [row[:] for row in settings["camera_matrix"]]
        # Recenter the Face camera from the public eye midpoint and cheek transition
        # in the original wide image. Use no fixture registration or damage label.
        for axis in range(3):
            matrix[axis][3] += (3.5 * matrix[axis][0] + 55.0 * matrix[axis][1]) * settings["orthographic_scale"] / 700
        recipe = ((.35, .40, 8.0), (-.50, .20, 4.4)) if slot == "s04" else ((-.40, .45, 8.0), (.45, .30, 4.4))
        job = {"project": str(REPO), "object": case["object_name"], "size": SIZE, "sha256": asset["sha256"],
               "front": {"matrix": matrix, "scale": .112}, "lighting": recipe,
               "skin_materials": settings["skin_materials"], "render_048": str(VERIFY / "m6_plugin_refine_opposite_eye_048/render048.py"),
               "render_048_studio": str(VERIFY / "m6_plugin_fengchi_native_refine_016/render_common.py")}
        if slot == "s01":
            assert archive["owned_copy"]["sha256"] == asset["sha256"] and archive["native"]["frame"] == [0,0.]
            job["archive_front_receipt"] = archive["images"]["front_material"]
            job["lighting"] = None
        setup = directory / "JOB.json"
        dump(setup, job)
        command = [str(BLENDER), "-b", "--factory-startup", "--disable-autoexec", "-t", "2", str(local),
                   "--python-exit-code", "1", "--python", str(HERE / "render_vision067.py"), "--", str(setup)]
        start = now()
        with (directory / "BLENDER.log").open("xb") as out:
            with subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT, cwd=directory,
                                  env={**os.environ, "BLENDER_USER_RESOURCES": str(directory / "profile")},
                                  creationflags=subprocess.CREATE_NO_WINDOW) as process:
                dump(directory / "SPAWN.json", {"pid": process.pid, "command": command})
                try:
                    code = process.wait(timeout=150)
                except subprocess.TimeoutExpired:
                    process.kill()
                    code = process.wait(timeout=8)
        render = directory / "RENDER.json"
        unchanged = pin(source) == original and pin(local)["sha256"] == original["sha256"]
        status = "pass" if code == 0 and unchanged and render.is_file() else "failed"
        prior = read(Path(old_frames[slot]["render"]["path"]))
        changes = {"066_source": old_frames[slot]["source"], "067_source": original,
                   "same_source_bytes": old_frames[slot]["source"]["sha256"] == original["sha256"],
                   "066_front": prior["views"]["front"], "066_lighting": prior["render_settings"],
                   "067_front": read(render)["views"]["front"] if render.is_file() else None,
                   "067_lighting": "048 original material studio" if slot == "s01" else recipe}
        if render.is_file():
            current = read(render)
            changes.update(pixels_per_mm_066=prior["images"]["front"]["width"] /
                           (prior["views"]["front"]["scale"]*1000*current["units_m"]),
                           pixels_per_mm_067=SIZE/(current["views"]["front"]["scale"]*1000*current["units_m"]))
        receipts[slot] = {"status": status, "render": pin(render) if render.is_file() else None, "source": original, "skin_materials": settings["skin_materials"],
                          "source_stable": unchanged, "exit": code, "wall_ns": now()-start, "historic_changes": changes}
        dump(directory / "CLOSED.json", receipts[slot])
        print(slot, status, receipts[slot]["wall_ns"]/1e9, flush=True)
    dump(output / "SUMMARY.json", {"cases": receipts, "source_roles": SLOTS, "generation": generation, "no_private_score_input": True})
    return all(row["status"] == "pass" for row in receipts.values())


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("generation")
    cli.add_argument("slots", nargs="+", choices=tuple(SLOTS))
    args = cli.parse_args()
    raise SystemExit(0 if prepare(args.generation, args.slots) else 1)
