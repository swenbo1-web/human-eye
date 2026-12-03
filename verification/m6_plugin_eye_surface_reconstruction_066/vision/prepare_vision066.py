"""Prepare isolated blind views and independent source-registration pins."""

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from time import perf_counter_ns as now


HERE = Path(__file__).resolve().parent
ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-EYE-SURFACE-RECONSTRUCTION-066/vision")
REPO = HERE.parents[2]
PREVIOUS = ROOT.parents[1] / "M6-PLUGIN-REGIONAL-MODELING-DIAGNOSIS-065"
FROZEN = PREVIOUS / "face/intake/FROZEN_CASES_001.json"
SLOTS = {"s01": "fengchi_v21_face", "s02": "controlled_face_current", "s03": "controlled_face_normal",
         "s04": "controlled_face_lighting"}
sys.path.insert(0, str(HERE.parents[1] / "m6_plugin_refine_yanyite_patch_060"))
from open060 import BLENDER, dump, pin


def prepare(generation, source, *, slots, face_energy):
    output = ROOT / "rasters" / generation
    output.mkdir(parents=True, exist_ok=False)
    cases = json.loads(FROZEN.read_bytes())
    receipts = {}
    for slot in slots:
        case = cases[SLOTS[slot]]
        directory = output / slot
        directory.mkdir()
        frozen = case["asset"]
        original = Path(frozen["path"])
        actual = pin(original)
        assert all(actual[key] == frozen[key] for key in ("sha256", "bytes"))
        local = directory / "scene.blend"
        shutil.copyfile(original, local)
        settings = case["case"]["settings"]
        lamp_a = ((-.40, .45, 1.0), (.45, .3, .55))
        lamp_b = ((.35, .40, 1.0), (-.50, .20, .55))
        task = {"runtime_source": str(source), "object": case["case"]["object_name"], "input_sha256": actual["sha256"],
                "directory": str(directory), "front": {"matrix": settings["camera_matrix"], "scale": settings["orthographic_scale"]},
                "size": 700, "lighting": {"energy": 320 if slot == "s01" else face_energy, "exposure": -2.0,
                                          "layout": lamp_b if slot == "s04" else lamp_a}}
        manifest = directory / "JOB.json"
        dump(manifest, task)
        command = [str(BLENDER), "-b", "--factory-startup", "--disable-autoexec", str(local), "--python-exit-code",
                   "1", "--python", str(HERE / "render_vision066.py"), "--", str(manifest)]
        began = now()
        with (directory / "STDOUT.log").open("xb") as out, (directory / "STDERR.log").open("xb") as err:
            with subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=out, stderr=err, cwd=directory,
                                  env={**os.environ, "BLENDER_USER_RESOURCES": str(directory / "blender_profile")},
                                  creationflags=subprocess.CREATE_NO_WINDOW) as proc:
                dump(directory / "SPAWN.json", {"pid": proc.pid, "command": command})
                try:
                    code = proc.wait(timeout=150)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    code = proc.wait(timeout=10)
        rendered = directory / "RENDER.json"
        unchanged = pin(original) == actual and pin(local)["sha256"] == actual["sha256"]
        status = "pass" if code == 0 and rendered.is_file() and unchanged else "failed"
        receipts[slot] = {"status": status, "exit_code": code, "wall_ns": now() - began, "source_stable": unchanged,
                          "source": actual, "render": pin(rendered) if rendered.is_file() else None,
                          "skin_materials": settings["skin_materials"]}
        dump(directory / "CLOSED.json", receipts[slot])
        print(slot, receipts[slot], flush=True)
    dump(output / "SUMMARY.json", {"cases": receipts, "generation": generation, "appearance_change_only": "s03 and s04 source identical"})
    return all(item["status"] == "pass" for item in receipts.values())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("generation")
    parser.add_argument("slots", nargs="+", choices=tuple(SLOTS))
    parser.add_argument("--source", type=Path, default=REPO)
    parser.add_argument("--face-energy", type=float, default=8.0)
    options = parser.parse_args()
    raise SystemExit(0 if prepare(options.generation, options.source, slots=options.slots,
                                  face_energy=options.face_energy) else 1)
