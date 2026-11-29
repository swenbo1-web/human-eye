"""Run the actual native preview, reduce, undo, restore and reopen checks once."""
from __future__ import annotations

import argparse
from base64 import b64decode
import json
from pathlib import Path
import subprocess
import sys
from time import perf_counter_ns
import traceback

import numpy as np
from PIL import Image

from wind_fixture import EXACT, FIXTURE, HERE, ORIGINAL, ROOT, native_job, pin, read, save
from wind_setup import prime_object_mode


PRIOR = HERE.parents[1] / "m6_plugin_fengchi_native_refine_016"
sys.path.insert(0, str(PRIOR))
import runtime016 as old

RADIUS = 0.007
STRENGTH = 0.00055
WEAKENED = 0.45
DIRECTION = [1, 0, 0]
SOURCE = "observe_eye_region"
PULL = "local_surface_pull"


class Stdio:
    def __init__(self, output, config):
        self.root = output
        self.i = 0
        self.out = (output / "CHILD_STDERR.bin").open("xb")
        self.p = subprocess.Popen([str(old.ctl.OFFICIAL_PYTHON), "-I", "-B", "-X", "utf8", str(HERE / "wind_service.py"),
                                   "--config", str(config)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self.out,
                                  creationflags=subprocess.CREATE_NO_WINDOW)

    def send(self, method, args, notification=False):
        self.i += 1
        req = {"jsonrpc": "2.0", "method": method, "params": args}
        if not notification:
            req["id"] = self.i
        token = f"{self.i:03}"
        sent = json.dumps(req, ensure_ascii=False, separators=(",", ":")).encode("utf8") + b"\n"
        (self.root / f"{token}.TX.bin").write_bytes(sent)
        began = perf_counter_ns()
        self.p.stdin.write(sent)
        self.p.stdin.flush()
        if notification:
            return None
        reply = self.p.stdout.readline()
        (self.root / f"{token}.RX.bin").write_bytes(reply)
        save(self.root / f"{token}.CLOCK.json", {"begin_ns": began, "end_ns": perf_counter_ns(),
                                                 "tx_bytes": len(sent), "rx_bytes": len(reply)})
        body = json.loads(reply)
        if body.get("id") != self.i:
            raise ValueError("Stdio request ID changed")
        return body["result"]

    def call(self, tool, params):
        result = self.send("tools/call", {"name": tool, "arguments": params})
        if result.get("isError"):
            raise ValueError(str(result["content"][0]["text"]))
        contents = result["content"]
        info = json.loads(contents[0]["text"])
        if info["status"] in ("observed", "preview_adjusted"):
            image, = [block for block in contents if block["type"] == "image"]
            (self.root / f"{self.i:03}.png").write_bytes(b64decode(image["data"], validate=True))
        return info

    def close(self):
        self.p.stdin.close()
        status = self.p.wait(timeout=15)
        self.out.close()
        if status != 0:
            raise ValueError("Private stdio did not close normally")
        return status


def raw_scope(output):
    owner, = [p for p in output.iterdir() if p.is_dir() and (p / "WIRE.jsonl").is_file()]
    return owner


def array_path(root, n):
    return root / f"{n:03}" / "NATIVE_EVALUATED.npz"


def exact_arrays(left, right, keys=None):
    with np.load(left, allow_pickle=False) as a, np.load(right, allow_pickle=False) as b:
        if keys is None:
            if set(a.files) != set(b.files):
                raise ValueError("Native array set changed")
            keys = a.files
        equality = {key: np.array_equal(a[key], b[key]) for key in keys}
    if not all(equality.values()):
        raise ValueError(f"Actual native array mismatch {equality}")
    return equality


def judge(root):
    preserve = ("base", "authored_corner_normals", "matrix_world")
    base, changed, weak, undone, restored = (array_path(root, n) for n in (1, 3, 5, 6, 8))
    exact_arrays(base, undone)
    exact_arrays(weak, restored)
    exact_arrays(changed, array_path(root, 4))
    exact_arrays(base, array_path(root, 7))
    for candidate in (changed, weak, restored):
        exact_arrays(base, candidate, preserve)
    with np.load(base, allow_pickle=False) as initial, np.load(changed, allow_pickle=False) as next_, np.load(
            weak, allow_pickle=False) as reduced:
        original, final, halfway = (doc["points"] for doc in (initial, next_, reduced))
        nonzero = np.any(original != final, axis=1)
        largest = float(np.linalg.norm(final-original, axis=1).max())
        lower = float(np.linalg.norm(halfway-original, axis=1).max())
        if not 0 < lower < largest or not np.array_equal(initial["base"], next_["base"]):
            raise ValueError("Evaluated shape-key strength was not real and reversible")
        tris = initial["native_triangles"]
        incident = np.nonzero(nonzero[tris].any(axis=1))[0]
        affected_corners = np.unique(initial["triangle_loops"][incident])
        changed_normals, = np.nonzero(np.any(initial["evaluated_corner_normals"] != next_["evaluated_corner_normals"], axis=1))
        normal_beyond = np.setdiff1d(changed_normals, affected_corners)
    raw = read(root / "003/NATIVE_OBSERVED.json")
    claims = raw["actual_write"]
    if int(nonzero.sum()) != claims["affected_source_vertices"] or claims["out_of_envelope_changed_vertices"]:
        raise ValueError("Actual and declared source scope differs")
    rendered = {}
    for role in ("front", "target_angle"):
        file = role + ".png"
        with Image.open(root / "003/before" / file) as a, Image.open(root / "003/after" / file) as b:
            changed_pixels = np.any(np.asarray(a.convert("RGB")) != np.asarray(b.convert("RGB")), axis=2)
            if not changed_pixels.any():
                raise ValueError(f"Rendering did not see the actual evaluated edit: {role}")
            rendered[role] = int(changed_pixels.sum())
    return {"raw_positions_changed": int(nonzero.sum()), "maximum_local_source_units": largest,
            "maximum_weakened_local_source_units": lower, "changed_evaluated_corner_normals": len(changed_normals),
            "changed_corner_normals_outside_incident_source_triangles": len(normal_beyond),
            "actual_render_changed_pixels": rendered, "unchanged_arrays_and_reversible_state_verified": True}


def main(label):
    if pin(ORIGINAL)["sha256"] != EXACT:
        raise ValueError("Original archived v21 bytes changed")
    start = perf_counter_ns()
    folder = ROOT / label
    folder.mkdir(exist_ok=False)
    fixture = read(FIXTURE / "PUBLIC.json")
    old.RUNTIME = folder
    old.CYCLE = folder.name
    gui, support = old.prepare_gui(fixture)
    slot = folder / "owned"
    slot.mkdir()
    owner = service = None
    report = {"status": "fail", "model_submissions": 0, "fixture": pin(FIXTURE / "PUBLIC.json"),
              "frozen_request": {"direction_world": DIRECTION, "radius_m": RADIUS, "strength_m": STRENGTH,
                                 "weaken_fraction": WEAKENED, "witness_position": "front center, eye-relative y +64"}}
    report["source_files"] = [pin(HERE / name) for name in ("wind_engineering.py", "wind_native.py", "wind_service.py",
                                                            "wind_mesh.py", "wind_pull.py", "prepare_wind.py", "wind_setup.py")]
    save(folder / "FREEZE.json", {**report, "gui_support": support})
    try:
        work, owner, _ = old.prepare_cell(slot, fixture, gui, support)
        report["native_guard"] = old.isolated_blender(owner)
        report["common_object_mode"] = prime_object_mode(owner)
        broker = slot / "service"
        broker.mkdir()
        config = slot / "SERVICE_CONFIG.json"
        save(config, {"work_root": str(slot), "root": str(broker), "variant": "B",
                      "host": owner.host, "port": owner.port, "blender_pid": owner.pid})
        service = Stdio(slot, config)
        service.send("initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "wind-017", "version": "1"}})
        service.send("notifications/initialized", {}, notification=True)
        catalog = service.send("tools/list", {})
        if {n["name"] for n in catalog["tools"]} != {SOURCE, PULL}:
            raise ValueError("Unexpected actual wind tool catalog")
        initial = service.call(SOURCE, {})
        if initial["status"] != "observed":
            raise ValueError(f"Actual initial observation unresolved: {initial}")
        rows = initial["witnesses"]
        target = rows[7]
        if target["status"] != "principal_transition_observed":
            raise ValueError(f"Predesignated witnessed lower-eye center unqualified: {target}")
        layers = service.call(SOURCE, {"mode": "layers"})
        if (layers["live_version_sha256"] != initial["live_version_sha256"] or
                not layers["layers"]["foreground_components"] or not any(row["status"] == "unknown" for row in rows)):
            raise ValueError("Actual native layer separation was not verified")
        changed = service.call(PULL, {"action": "preview", "witness": target["witness"], "direction_world": DIRECTION,
                                     "radius_m": RADIUS, "strength_m": STRENGTH})
        if changed["status"] != "preview_adjusted":
            raise ValueError(f"Actual fixed preview was not applied: {changed}")
        read_after = service.call(SOURCE, {"mode": "compare_geometry"})
        weakened = service.call(PULL, {"action": "weaken", "fraction": WEAKENED})
        undone = service.call(PULL, {"action": "undo"})
        read_undone = service.call(SOURCE, {"at": {"view": target["view"], "pixel": target["pixel"]}})
        restored = service.call(PULL, {"action": "restore"})
        for item in (weakened, undone, restored):
            if item["status"] != "preview_adjusted":
                raise ValueError(f"Actual preview state transition did not occur: {item}")
        if (len({initial["live_version_sha256"], changed["live_version_sha256"], weakened["live_version_sha256"]}) != 3
                or read_after["live_version_sha256"] != changed["live_version_sha256"]
                or undone["live_version_sha256"] != initial["live_version_sha256"]
                or read_undone["live_version_sha256"] != initial["live_version_sha256"]
                or read_undone["witnesses"][0]["witness"] != target["witness"]
                or restored["live_version_sha256"] != weakened["live_version_sha256"]):
            raise ValueError("Actual edit, weaken, undo and restore versions are inconsistent")
        native = raw_scope(broker)
        report["native_state"] = judge(native)
        dest = owner.workspace / "result.blend"
        literal = repr(str(dest))
        outcome = owner.run("import bpy\nresult=bpy.ops.wm.save_as_mainfile(filepath="+literal+
                            ",copy=True,check_existing=False,relative_remap=False)\nprint(sorted(result))", timeout_s=25)
        save(folder / "ACTUAL_SAVE.json", outcome)
        if outcome["response"]["status"] != "success" or not dest.exists():
            raise ValueError("Ordinary real Blender could not save the selected private preview")
        report["saved"] = pin(dest)
        service_exit = service.close()
        service = None
        report["service_exit"] = service_exit
        report["native_close"] = owner.close()
        if report["native_close"]["exit_code"] != 0 or report["native_close"]["released_port"]["any_listener"]:
            raise ValueError("Owned GUI close is unresolved")
        reopened, process = native_job(folder / "independent_reopen", dest, "independent_reopen", views=True)
        if reopened["pid"] == owner.pid:
            raise ValueError("Opened the save on the initial Blender PID")
        exact_arrays(array_path(native, 8), reopened["evaluated"]["path"])
        report["independent_reopen"] = {"receipt": pin(folder / "independent_reopen/RESULT.json"), "process": process,
                                       "native_arrays_exact": True}
        report["status"] = "pass"
    except Exception:
        report["error"] = traceback.format_exc()
    finally:
        if service:
            try:
                report["service_exit"] = service.close()
            except Exception:
                report["service_close_error"] = traceback.format_exc()
        if owner and not owner.closed:
            try:
                report["native_close"] = owner.close()
            except Exception:
                report["native_close_error"] = traceback.format_exc()
        report["protected_archived_source_unchanged"] = pin(ORIGINAL)["sha256"] == EXACT
        report["wall_ns"] = perf_counter_ns() - start
        print(report["status"], report.get("error", ""), save(folder / "RESULT.json", report), flush=True)


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--label", required=True)
    main(args.parse_args().label)
