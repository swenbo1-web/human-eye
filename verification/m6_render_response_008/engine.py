"""Execute the registered perturbations and one frozen final edit on owned copies."""

import argparse
from contextlib import contextmanager
import hashlib
import json
import msvcrt
from pathlib import Path
import shutil
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from background import run_job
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


def prepare_rows(phase, directory, source, plan, solver):
    initial = require(source["initial"]["blend"])
    owned = HERE / "private/input/initial.blend"
    if owned.exists():
        local = identity(owned)
        ref = source["initial"]["blend"]
        if local["sha256"] != ref["sha256"] or local["bytes"] != ref["bytes"]:
            raise ValueError("owned initial file changed")
    else:
        owned.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(initial, owned)
    packet = require(source["initial"]["packet"])
    require(source["original"])
    spec = read(require(source["initial"]["spec"]))
    if spec["object_name"] != "surface" or spec["ell"] != source["ell"] or source["ell"] != plan["ell"]:
        raise ValueError("frozen asset spec mismatch")
    budget = min(spec["max_operation_displacement_m"], spec["max_cumulative_displacement_m"])
    with np.load(packet, allow_pickle=False) as current:
        editable = current["I_ids"]
        full_ids = current["source_ids"]
    step = source["ell"] * solver["h_over_ell"]
    if phase == "probes":
        fields = require(read("WEIGHTS.json")["fields"])
        with np.load(fields, allow_pickle=False) as weights:
            ids = weights["source_ids"]
            w = weights["weights"]
        if not np.array_equal(ids, full_ids) or w.shape != ids.shape or not np.isfinite(w).all() or (w < 0).any() or (w > 1).any():
            raise ValueError("invalid frozen weight field")
        active = w > 0
        if not active.any():
            active[np.flatnonzero(ids == editable.min())[0]] = True
        ids, w = ids[active], w[active]
        if not np.isin(ids, editable).all():
            raise ValueError("nonzero weight outside editable domain")
        views = source["views"]
        expected_images = source["images"]["current"]
        tags_and_values = []
        for ordinal, tag in enumerate(TAGS):
            axis, sign = ordinal // 2, 1 if ordinal % 2 == 0 else -1
            delta = np.zeros((len(ids), 3), dtype=np.float64)
            delta[:, axis] = sign * step * w
            payload = directory / tag / "q.npz"
            same_payload(payload, ids, delta)
            tags_and_values.append((tag, payload, axis, sign))
    else:
        freeze = read("PROPOSAL_FREEZE.json")
        if freeze["status"] != "proposal_frozen":
            raise ValueError("final render requires immutable proposal")
        for key in ("payload", "initial_packet", "weights", "solution", "plan", "inputs", "probes"):
            require(freeze[key])
        if require(freeze["initial_packet"]) != packet:
            raise ValueError("final bound to another initial geometry")
        # The held-out view becomes available only after this hash verification.
        holdout = read("HOLDOUT_BINDING.json")
        if holdout["proposal_freeze"] != identity(HERE / "PROPOSAL_FREEZE.json"):
            raise ValueError("holdout binding must follow the exact proposal freeze")
        views = source["views"] + [holdout["current"]["camera"]["specification"]]
        expected_images = source["images"]["current"] + [holdout["current"]]
        tags_and_values = [("final", require(freeze["payload"]), None, None)]
    candidates = []
    for tag, payload, axis, sign in tags_and_values:
        with np.load(payload, allow_pickle=False) as data:
            ids, values = data["source_ids"], data["displacements_world"]
            if not len(ids) or not np.isin(ids, editable).all() or not np.isfinite(values).all() or values.shape != (len(ids), 3):
                raise ValueError("invalid engine payload")
            if np.linalg.norm(values, axis=1).max() > budget:
                raise ValueError("engine payload exceeds inherited budget")
        folder = directory / tag
        folder.mkdir(parents=True, exist_ok=True)
        candidates.append(dict(tag=tag, axis=axis, sign=sign, directory=str(folder),
            operation_id="response_" + tag, initial_blend=absolute_identity(owned), initial_packet=absolute_identity(packet),
            payload=absolute_identity(payload), output_blend=str(folder / "model.blend"), object_name=spec["object_name"],
            source_original=str(require(source["original"])), views=views))
    return candidates, expected_images, step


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


def execute(phase):
    started, cpu = time.perf_counter(), time.process_time()
    plan = read("PLAN.json")
    sources = read("EXECUTION_FREEZE.json")
    for row in sources["files"]:
        require(row)
    source = read("INPUTS.json")
    directory = HERE / "private" / ("p" if phase == "probes" else "f")
    output = HERE / ("PROBES.json" if phase == "probes" else "FINAL.json")
    with exclusive_run(directory):
        candidates, expected_images, step = prepare_rows(phase, directory, source, plan, plan["solver"])
        workers = {key:absolute_identity(HERE / name) for key,name in WORKERS.items()}
        state_path = directory / "state.json"
        binding = dict(candidates=candidates, workers=workers, original=absolute_identity(require(source["original"])),
            plan=identity(HERE / "PLAN.json"), input_binding=identity(HERE / "INPUTS.json"))
        digest = hashlib.sha256(json.dumps(binding, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        if output.exists():
            cached = read(output)
            if cached["binding_sha256"] != digest:
                raise ValueError("cached engine run binding changed")
            state = read(require(cached["worker_state"]))
            if candidate_results(candidates, state, expected_images) != cached["candidates"]:
                raise ValueError("cached engine results differ from current evidence")
            if phase == "final":
                verify_reuse = dict(status="complete_reused", phase=phase, result=identity(output), new_Blender_processes=0,
                                    wall_s=time.perf_counter()-started, CPU_s=time.process_time()-cpu)
                if not (HERE / "FINAL_REUSE.json").exists():
                    write("FINAL_REUSE.json", verify_reuse)
            print(dict(phase=phase, reused=True, processes=0))
            return
        prefix = "rr_" + phase
        attempt = recover_prior_attempts(directory, prefix)
        label = prefix + "_" + str(attempt).zfill(2)
        job = dict(binding, binding_sha256=digest, batch_job_label=label, current_blend=candidates[0]["initial_blend"]["path"], state_path=str(state_path))
        result = run_job("response_worker.py", job, label)
        state = read(require(result["receipt"]["state"]))
        rows = candidate_results(candidates, state, expected_images)
        total = sum(len(row["images"]) for row in rows)
        record = dict(cycle_id=plan["cycle_id"], phase=phase, status="complete", binding_sha256=digest, worker_state=identity(state_path),
            worker_job=identity(HERE / "private/jobs" / label / "run.json"), candidates=rows,
            step_source_unit=step, images=total, new_Blender_processes=1,
            worker_invocations=result["receipt"]["operation_counts"]["worker_invocations"],
            reused_steps=result["receipt"]["operation_counts"]["reused_steps"],
            recovered_saved_outputs=result["receipt"]["operation_counts"]["recovered_saved_outputs"],
            wall_s=time.perf_counter()-started, CPU_s=time.process_time()-cpu)
        if phase == "final":
            record["candidate"] = rows[0]
        write(output, record)
    print(dict(phase=phase, images=total, process=label))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("phase", choices=("probes", "final"))
    execute(parser.parse_args().phase)
