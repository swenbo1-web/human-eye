"""Persist the exact 009 probe execution and recovery helpers for this batch."""

from contextlib import contextmanager
import json
import msvcrt
from pathlib import Path
import shutil
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from common import identity, read, write
import numpy as np

TAGS = ("xplus", "xminus", "yplus", "yminus", "zplus", "zminus")
WORKERS = {"edit": "blender_edit.py", "read": "blender_read.py", "render": "blender_render.py"}


def absolute(value):
    path = Path(value)
    return (HERE / path).resolve()


def require(row):
    path = absolute(row["path"])
    actual = identity(path)
    if any(row[k] != actual[k] for k in ("bytes", "sha256")):
        raise ValueError("bound artifact changed: " + str(path))
    return path


def absolute_identity(path):
    path = absolute(path)
    return dict(identity(path), path=str(path))


@contextmanager
def exclusive_run(directory):
    directory.mkdir(parents=True, exist_ok=True)
    with (directory / "run.lock").open("a+b") as stream:
        if stream.seek(0, 2) == 0:
            stream.write(b"0")
            stream.flush()
        stream.seek(0)
        msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
        try:
            yield
        finally:
            stream.seek(0)
            msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)


def engine_processes():
    # The shell command itself has no Blender executable or batch-owned Python name.
    query = ("Get-CimInstance Win32_Process -ErrorAction Stop | Where-Object Name -eq 'blender.exe' | "
             "Select-Object ProcessId,CommandLine | ConvertTo-Json -Compress")
    proc = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", query],
                          capture_output=True, check=True, timeout=20, creationflags=subprocess.CREATE_NO_WINDOW)
    if not proc.stdout.strip():
        return []
    rows = json.loads(proc.stdout)
    return rows if isinstance(rows, list) else [rows]


def recover_prior_attempts(directory, prefix):
    attempts = sorted((HERE / "private/jobs").glob(prefix + "_*"))
    if not attempts:
        return 0
    for folder in attempts:
        monitor = HERE / "private/processes" / ("b_" + folder.name + ".json")
        if monitor.exists():
            status = read(monitor)
            if status.get("status") in ("completed", "failed") and type(status.get("returncode")) is int:
                continue
        if any(str(folder).casefold() in (row.get("CommandLine") or "").casefold() for row in engine_processes()):
            raise RuntimeError("prior owned Blender still active: " + folder.name)
    state_path = directory / "state.json"
    prior_state = identity(state_path) if state_path.exists() else None
    if prior_state:
        archive = directory / ("before_retry_" + str(len(attempts)).zfill(2) + ".json")
        if not archive.exists():
            shutil.copyfile(state_path, archive)
    write(directory / ("recovery_" + str(len(attempts)).zfill(2) + ".json"),
          dict(verified_no_prior_live_owned_job=True, prior_state=prior_state, attempts=[str(folder) for folder in attempts],
               checked_epoch=time.time(), scope="Worker validates committed files and resumes at missing step."))
    return len(attempts)


def same_payload(path, ids, values):
    if path.exists():
        with np.load(path, allow_pickle=False) as stored:
            if set(stored.files) != {"source_ids", "displacements_world"} or not np.array_equal(stored["source_ids"], ids) or not np.array_equal(stored["displacements_world"], values):
                raise ValueError("prior probe payload differs from frozen plan")
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(path, source_ids=ids, displacements_world=values)


def candidate_results(candidates, state, expected_images):
    cameras = {row["role"]: row["camera"] for row in expected_images}
    results = []
    for actual in candidates:
        tag = actual["tag"]
        entry = state["candidates"][tag]
        if entry["status"] != "complete" or entry["native_verification"]["status"] != "pass":
            raise ValueError("engine candidate is incomplete")
        for step in ("read", "render"):
            for key in ("receipt", "run", "job", "worker"):
                require(entry[step][key])
        reader = read(require(entry["read"]["receipt"]))
        render = read(require(entry["render"]["receipt"]))
        for key in ("readback_npz", "scene_signature_json", "input_blend"):
            require(reader[key])
        if reader["input_blend"] != render["current_blend"]:
            raise ValueError("reader and render disagree on saved model identity")
        images = []
        for view in render["views"]:
            role = "current_" + view["specification"]["name"]
            camera = {key: view[key] for key in ("specification", "camera_matrix_world", "world_to_image_affine_2_by_3", "world_to_image_offset", "pixel_convention")}
            if camera != cameras[role]:
                raise ValueError("generated camera differs from frozen one: " + role)
            require(view["image"])
            images.append(dict(view["image"], role=role, camera=camera))
        writer = entry["edit"].get("receipt")
        if writer:
            require(writer)
        results.append(dict(tag=tag, axis=actual["axis"], sign=actual["sign"], payload=actual["payload"],
            writer_receipt=writer, saved_blend=reader["input_blend"], readback=reader["readback_npz"],
            scene=reader["scene_signature_json"], reader_receipt=entry["read"]["receipt"], render_receipt=entry["render"]["receipt"],
            images=images, steps={kind:entry[kind] for kind in ("edit", "read", "render")},
            same_PID_when_fresh_disk_reopen=entry["read"]["PID"] == entry["render"]["PID"]))
    return results


